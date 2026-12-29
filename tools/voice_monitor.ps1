# Read-only transcript relay, invoked with redirected pipes after a browser join.
$ErrorActionPreference = 'Stop'
if (![Console]::IsOutputRedirected -or ![Console]::IsInputRedirected) { exit 1 }
$socket = [Net.WebSockets.ClientWebSocket]::new()
$cancel = [Threading.CancellationTokenSource]::new(245000)
try {
    $id = [Console]::ReadLine()
    if ($id -cnotmatch '^[A-Za-z0-9_-]{1,160}$') { exit 1 }
    $socket.Options.SetRequestHeader('Authorization', 'Bearer ' + [Console]::ReadLine())
    $socket.Options.Proxy = $null
    $uri = [Uri]::new('wss://api.retellai.com/v2/monitor-call/' + $id)
    [void]$socket.ConnectAsync($uri, $cancel.Token).GetAwaiter().GetResult()
    $buf = [byte[]]::new(8192)
    while ($socket.State -eq 'Open') {
        $frame = [IO.MemoryStream]::new()
        try {
            do {
                $part = $socket.ReceiveAsync([ArraySegment[byte]]::new($buf), $cancel.Token).GetAwaiter().GetResult()
                if ($part.MessageType -ne 'Text' -or ($frame.Length + $part.Count) -gt 262144) { exit 1 }
                $frame.Write($buf, 0, $part.Count)
            } until ($part.EndOfMessage)
            [Console]::WriteLine([Convert]::ToBase64String($frame.ToArray()))
        } finally { $frame.Dispose() }
    }
} catch { exit 1 }
finally { $cancel.Dispose(); $socket.Dispose() }
