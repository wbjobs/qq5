using System.Collections.Concurrent;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.Json;

namespace FighterServer.Network;

public class PlayerConnection
{
    public int PlayerId { get; set; }
    public IPEndPoint EndPoint { get; set; } = null!;
    public int LastSeenFrame { get; set; }
    public DateTime LastActiveTime { get; set; }
    public ConcurrentDictionary<int, int> InputBuffer { get; set; } = new();
    public string? PendingCombo { get; set; }
}

public class InputFrameData
{
    public int Frame { get; set; }
    public int P1Input { get; set; }
    public int P2Input { get; set; }
    public bool P1Special { get; set; }
    public bool P2Special { get; set; }
}

public class UdpNetworkServer
{
    private readonly int _port;
    private readonly UdpClient _udpClient;
    private readonly ConcurrentDictionary<int, PlayerConnection> _players = new();
    private readonly ConcurrentDictionary<int, InputFrameData> _frameInputs = new();
    private int _nextPlayerId = 1;
    private int _currentFrame = 0;
    private bool _running;

    public event Action<int, int, int>? OnInputReceived;
    public event Action<int, string>? OnComboAttempt;
    public event Action<int>? OnPlayerJoined;

    public int PlayerCount => _players.Count;
    public int CurrentFrame => _currentFrame;

    public UdpNetworkServer(int port = 8888)
    {
        _port = port;
        _udpClient = new UdpClient(port);
    }

    public void Start()
    {
        _running = true;
        var listenThread = new Thread(ListenLoop)
        {
            IsBackground = true
        };
        listenThread.Start();
        Console.WriteLine($"UDP Server started on port {_port}");
    }

    public void Stop()
    {
        _running = false;
        _udpClient.Close();
    }

    public PlayerConnection? GetPlayer(int playerId)
    {
        _players.TryGetValue(playerId, out var player);
        return player;
    }

    public IEnumerable<PlayerConnection> GetAllPlayers()
    {
        return _players.Values;
    }

    public bool HasInputForFrame(int playerId, int frame)
    {
        if (!_players.TryGetValue(playerId, out var player))
            return false;
        return player.InputBuffer.ContainsKey(frame);
    }

    public int GetInput(int playerId, int frame)
    {
        if (!_players.TryGetValue(playerId, out var player))
            return 0;
        player.InputBuffer.TryGetValue(frame, out var input);
        return input;
    }

    public string? GetPendingCombo(int playerId)
    {
        if (!_players.TryGetValue(playerId, out var player))
            return null;
        var combo = player.PendingCombo;
        player.PendingCombo = null;
        return combo;
    }

    public void SetFrameInputs(int frame, int p1Input, int p2Input, bool p1Special, bool p2Special)
    {
        _frameInputs[frame] = new InputFrameData
        {
            Frame = frame,
            P1Input = p1Input,
            P2Input = p2Input,
            P1Special = p1Special,
            P2Special = p2Special
        };
        _currentFrame = frame;

        BroadcastFrameData(frame, p1Input, p2Input, p1Special, p2Special);
    }

    private void BroadcastFrameData(int frame, int p1Input, int p2Input, bool p1Special, bool p2Special)
    {
        var frameData = new
        {
            type = "frame",
            frame,
            confirmed_frame = frame,
            p1_input = p1Input,
            p2_input = p2Input,
            p1_special = p1Special,
            p2_special = p2Special
        };

        var json = JsonSerializer.Serialize(frameData);
        var data = Encoding.UTF8.GetBytes(json);

        foreach (var player in _players.Values)
        {
            try
            {
                _udpClient.Send(data, data.Length, player.EndPoint);
            }
            catch (Exception ex)
            {
                Console.WriteLine($"Error broadcasting to player {player.PlayerId}: {ex.Message}");
            }
        }
    }

    private void ListenLoop()
    {
        while (_running)
        {
            try
            {
                var remoteEndPoint = new IPEndPoint(IPAddress.Any, 0);
                var data = _udpClient.Receive(ref remoteEndPoint);
                var message = Encoding.UTF8.GetString(data);

                HandleMessage(message, remoteEndPoint);
            }
            catch (SocketException)
            {
                if (!_running) break;
            }
            catch (Exception ex)
            {
                Console.WriteLine($"Error in listen loop: {ex.Message}");
            }
        }
    }

    private void HandleMessage(string message, IPEndPoint endPoint)
    {
        try
        {
            using var doc = JsonDocument.Parse(message);
            var root = doc.RootElement;
            var type = root.GetProperty("type").GetString();

            switch (type)
            {
                case "join":
                    HandleJoin(endPoint);
                    break;
                case "input":
                    HandleInput(root, endPoint);
                    break;
            }
        }
        catch (Exception ex)
        {
            Console.WriteLine($"Error handling message: {ex.Message}");
        }
    }

    private void HandleJoin(IPEndPoint endPoint)
    {
        if (_players.Count >= 2)
        {
            SendMessage(endPoint, new { type = "error", message = "Game is full" });
            return;
        }

        var existingPlayer = _players.Values.FirstOrDefault(p =>
            p.EndPoint.Address.Equals(endPoint.Address) && p.EndPoint.Port == endPoint.Port);

        if (existingPlayer != null)
        {
            SendMessage(endPoint, new { type = "joined", player_id = existingPlayer.PlayerId });
            return;
        }

        int playerId = _nextPlayerId++;
        var player = new PlayerConnection
        {
            PlayerId = playerId,
            EndPoint = endPoint,
            LastActiveTime = DateTime.Now
        };

        _players[playerId] = player;
        SendMessage(endPoint, new { type = "joined", player_id = playerId });

        Console.WriteLine($"Player {playerId} joined from {endPoint}");
        OnPlayerJoined?.Invoke(playerId);

        if (_players.Count == 2)
        {
            Console.WriteLine("Both players connected. Game starting.");
        }
    }

    private void HandleInput(JsonElement root, IPEndPoint endPoint)
    {
        var playerId = root.GetProperty("player_id").GetInt32();
        var frame = root.GetProperty("frame").GetInt32();
        var input = root.GetProperty("input").GetInt32();

        if (_players.TryGetValue(playerId, out var player))
        {
            player.LastActiveTime = DateTime.Now;
            player.LastSeenFrame = frame;
            player.InputBuffer[frame] = input;

            if (root.TryGetProperty("combo", out var comboProp))
            {
                var combo = comboProp.GetString();
                if (!string.IsNullOrEmpty(combo))
                {
                    player.PendingCombo = combo;
                    OnComboAttempt?.Invoke(playerId, combo);
                }
            }

            OnInputReceived?.Invoke(playerId, frame, input);
        }
    }

    private void SendMessage(IPEndPoint endPoint, object message)
    {
        try
        {
            var json = JsonSerializer.Serialize(message);
            var data = Encoding.UTF8.GetBytes(json);
            _udpClient.Send(data, data.Length, endPoint);
        }
        catch (Exception ex)
        {
            Console.WriteLine($"Error sending message: {ex.Message}");
        }
    }
}
