export function setupMicrophone(status) {
  const dialog = document.querySelector('#audio')
  const get = selector => dialog.querySelector(selector)
  const audio = get('audio'), meter = get('meter'), record = get('#record'), stop = get('#stop')
  const discard = get('#discard'), message = get('#audioMessage')
  const level = get('#levelLabel')
  let stream, context, recorder, timer, frame, url, epoch = 0

  function release() {
    clearTimeout(timer)
    cancelAnimationFrame(frame)
    if (recorder?.state === 'recording') recorder.stop()
    stream?.getTracks().forEach(track => track.stop())
    context?.close().catch(() => {})
    recorder = context = stream = null
    meter.value = 0
    stop.hidden = true
  }

  function reset() {
    epoch++
    release()
    audio.onerror = audio.oncanplay = audio.onplay = audio.onended = null
    audio.pause()
    audio.removeAttribute('src')
    audio.load()
    if (url) URL.revokeObjectURL(url)
    url = null
    audio.hidden = discard.hidden = true
    record.disabled = record.hidden = false
    message.textContent = ''
    level.textContent = 'Permission required'
    if (document.getElementById('microphone').dataset.state === 'Checking') status('microphone', 'Not tested')
  }

  function failed(reason) {
    reset()
    status('microphone', 'Unavailable')
    level.textContent = 'Test stopped'
    message.textContent = reason
  }

  function finish() {
    if (!recorder) return
    release()
    level.textContent = 'Recording stopped'
    message.textContent = 'Preparing playback…'
  }

  document.querySelector('#openMic').onclick = () => dialog.showModal()
  get('#closeMic').onclick = () => dialog.close()
  dialog.onclose = reset
  discard.onclick = () => {
    reset()
    message.textContent = 'Recording discarded.'
    record.focus()
  }
  window.addEventListener('hashchange', () => { if (dialog.open) dialog.close() })
  stop.onclick = finish
  window.addEventListener('pagehide', reset)
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && dialog.open) dialog.close()
  })

  record.onclick = async () => {
    reset()
    const id = epoch
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder || !window.AudioContext) {
      status('microphone', 'Not configured')
      message.textContent = 'Audio capture needs a supported browser on localhost.'
      return
    }
    record.disabled = true
    status('microphone', 'Checking', 'Checking…')
    message.textContent = 'Waiting for microphone permission…'
    try {
      context = new AudioContext()
      await context.resume()
      if (id !== epoch) return
      const media = await navigator.mediaDevices.getUserMedia({audio: true})
      if (id !== epoch || !dialog.open || document.hidden) {
        media.getTracks().forEach(track => track.stop())
        if (id === epoch) reset()
        return
      }
      stream = media
      const analyser = context.createAnalyser()
      context.createMediaStreamSource(stream).connect(analyser)
      const samples = new Float32Array(analyser.fftSize)
      let detected = false
      let previousSecond = -1
      const chunks = []
      const capture = new MediaRecorder(media)
      recorder = capture
      media.getAudioTracks()[0].onended = () => {
        if (id === epoch) failed('Microphone disconnected. Reconnect and try again.')
      }
      capture.ondataavailable = event => { if (id === epoch && event.data.size) chunks.push(event.data) }
      capture.onerror = () => { if (id === epoch) failed('Capture failed. Check the microphone and retry.') }
      capture.onstop = () => {
        if (id !== epoch) return
        release()
        if (!chunks.length) return failed('No audio captured. Record for a little longer.')
        url = URL.createObjectURL(new Blob(chunks, {type: capture.mimeType}))
        audio.onplay = () => { if (id === epoch) level.textContent = 'Playing sample' }
        audio.onended = () => { if (id === epoch) level.textContent = 'Playback finished' }
        audio.src = url
        audio.hidden = discard.hidden = false
        audio.oncanplay = () => {
          if (id !== epoch) return
          status('microphone', detected ? 'Available' : 'Unavailable', detected ? 'Available' : 'No audio')
          level.textContent = detected ? 'Audio detected' : 'No audio detected'
          message.textContent = detected ? 'Sample ready. Play it to check the sound.' :
            'No audio detected. Check the input level and try again.'
        }
        audio.onerror = () => { if (id === epoch) failed('Playback unavailable. Retry in Chromium.') }
      }
      capture.start()
      const start = performance.now()
      timer = setTimeout(finish, 9900)
      stop.hidden = false
      stop.focus()
      record.hidden = true
      function draw() {
        analyser.getFloatTimeDomainData(samples)
        let energy = 0
        for (const sample of samples) energy += sample * sample
        meter.value = Math.min(1, Math.sqrt(energy / samples.length) * 5)
        if (meter.value > .025) detected = true
        const second = Math.max(0, Math.ceil(10 - (performance.now() - start) / 1000))
        if (second !== previousSecond) {
          previousSecond = second
          level.textContent = detected ? 'Audio detected' : 'Listening…'
          message.textContent = 'Recording · ' + second + ' s left'
        }
        frame = requestAnimationFrame(draw)
      }
      draw()
    } catch (error) {
      if (id === epoch) failed(error.name === 'NotFoundError' ? 'No input device found. Connect a microphone and retry.' :
        error.name === 'NotAllowedError' ?
        'Permission denied. Allow microphone access in browser site settings, then retry.' :
        'Microphone unavailable. Check your device and try again.')
    }
  }
}
