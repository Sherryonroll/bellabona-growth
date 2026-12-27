// All references point to authored local SVG symbols. No input becomes markup or an attribute.
const landmarks = new Map([
  ['nuremberg', 'old-town'], ['hamburg', 'harbour'], ['munich', 'bavaria'], ['berlin', 'capital'],
  ['cottbus', 'clock'], ['leipzig', 'monument'], ['cologne', 'cathedral'], ['frankfurt', 'business']
])
const walls = ['#fff0cc', '#ffc68a', '#f4dbb4', '#98b7a0', '#ed9965', '#fbeacc']
const roofs = ['#b84f34', '#e47942', '#325b48', '#95523c']
const greens = ['#386745', '#6a9856', '#285842', '#91ab56']

// Stable across refreshes and unrelated revisions. No global random state or retained city cache.
function generator(key) {
  let state = 2166136261
  for (const char of key) state = Math.imul(state ^ char.codePointAt(0), 16777619)
  return (a, b) => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0
    return a + Math.floor(state / 4294967296 * (b - a + 1))
  }
}

function svg(tag, attributes) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag)
  for (const [k,v] of Object.entries(attributes)) node.setAttribute(k, v)
  return node
}
const path = (d, fill) => svg('path', {d,fill})
const rect = (x,y,width,height,fill) => svg('rect',{x,y,width,height,fill})
const symbol = (id,x=0,y=0,scale=1,color='currentColor') =>
  svg('use',{href:'#' + id,transform:'translate(' + x + ' ' + y + ') scale(' + scale + ')',color})

// Lots tile a horizontal interval. Roof height stays inside each lot's height budget.
function district(layer, random, left, right, count, base, ceiling) {
  const pick = list => list[random(0,list.length-1)]
  const lot = Math.floor((right-left)/count)
  for (let i=0; i<count; i++) {
    const x = left + i*lot + 1, w = lot - 3
    const h = random(Math.floor(ceiling*.38),ceiling)
    const y = base-h, roof = pick(roofs), type = random(0,3)
    const block = svg('g',{transform:'translate(' + x + ' ' + y + ')'})
    block.append(rect(0,0,w,h,pick(walls)),rect(Math.floor(w*.74),0,Math.ceil(w*.26),h,'#18352722'))
    if (type === 0) block.append(rect(0,-4,w,5,roof),rect(5,-9,10,5,'#527561'))
    if (type === 1) block.append(path('M0 0 L'+w*.5+' -19 L'+w+' 0Z',roof))
    if (type === 2) block.append(path('M0 0 L7 -14 H'+(w-7)+' L'+w+' 0Z',roof))
    if (type === 3) block.append(path('M0 0 V-12 L'+w+' 0Z',roof))
    const columns = random(2,Math.min(5,Math.floor(w/9)))
    const pitch = random(11,15)
    for (let row=6; row<h-7; row+=pitch) {
      for (let col=0; col<columns; col++) {
        const cx = (col+.5)*w/columns
        block.append(rect(cx-2.6,row,5.2,6,pick(['#30584c','#516957','#fff1b3'])))
      }
    }
    layer.append(block)
  }
}

export function paintCity(acceptedName) {
  const start = performance.now()
  const key = acceptedName.trim().normalize('NFC').toLowerCase()
  const random = generator(key)
  const landmark = landmarks.get(key)
  const scene = svg('g',{id:'scene','data-style':landmark || 'procedural'})
  const sunX = landmark ? random(330,485) : random(195,520)
  scene.append(svg('circle',{cx:sunX,cy:84,r:random(51,74),fill:'#ff9760'}))
  for (const x of [random(28,154),random(400,470)]) {
    scene.append(path('M'+x+' '+random(40,85)+'q18-17 42-11q36-38 68 3q34-4 44 8Z','#fff8e9'))
  }
  for (let i=0;i<3;i++) scene.append(symbol('bird',random(73,215),random(14,48),random(5,9)/10))
  scene.append(path('M0 228Q150 '+random(38,113)+' 336 111T640 '+random(52,101)+'V230H0Z','#c4d8ac'),
    path('M17 228Q244 '+random(2,88)+' 393 125T640 96V230H17Z','#8cb593'))
  if (landmark) {
    district(scene,random,115,212,3,155,56)
    district(scene,random,527,640,3,155,75)
    scene.append(symbol(landmark))
    if (landmark === 'old-town') {
      for (let i=0;i<8;i++) scene.append(symbol('home',171+45*i,155,random(67,78)/100,roofs[random(0,3)]))
    } else if (landmark !== 'harbour') {
      district(scene,random,200,301,3,158,43)
      district(scene,random,452,545,3,158,49)
    }
  } else {
    const count = random(7,13), left = random(72,157)
    const mid = random(285,429), high = random(89,126)
    district(scene,random,left,mid,Math.min(Math.floor((mid-left)/28),Math.ceil(count/2)),156,high)
    district(scene,random,mid,634,Math.floor(count/2),156,random(62,126))
    district(scene,random,random(106,191),random(435,571),random(4,8),169,random(42,64))
  }
  scene.append(path('M50 198Q116 150 196 152H640V204Z','#6c9e64'))
  if (landmark === 'old-town' || landmark === 'harbour' || (!landmark && random(0,1))) {
    scene.append(path('M108 188L161 157H640V190Z','#78b3ab'),
      path('M189 175h136l-33 4zm230-8h115l-58 4zM344 183h142l-81 4z','#e6edcd'))
    if (landmark !== 'harbour') {
      scene.append(path('M175 154Q385 134 616 154V184H561a50 25 0 0 0-100 0h-20a54 27 0 0 0-108 0h-20a50 23 0 0 0-100 0h-38Z','#326451'),
        svg('path',{d:'M175 154Q385 134 616 154',stroke:'#ffefbd','stroke-width':4,fill:'none'}))
    }
  }
  for (const x of [random(73,124),random(130,183),random(500,548),random(565,616)]) {
    scene.append(symbol('tree',x,190,random(85,165)/100,greens[random(0,3)]))
  }
  scene.append(path('M0 230Q78 179 188 183H640V230Z','#436c4e'),
    path('M56 230Q117 199 176 199H640V230Z','#b7b595'),
    svg('path',{d:'M118 219H640',stroke:'#ffefbd','stroke-width':2,'stroke-dasharray':'17 12'}))
  const van = svg('g',{class:'arrival'})
  van.append(symbol('lunch-van',random(164,444),154,1.26))
  scene.append(van)
  const edge = random(65,118)
  for (const x of [edge-34,edge,edge+27,564,594,631]) {
    scene.append(svg('ellipse',{cx:x,cy:229,rx:random(22,39),ry:random(14,42),fill:greens[random(0,3)]}))
  }
  document.getElementById('scene').replaceWith(scene)
  return performance.now() - start
}
