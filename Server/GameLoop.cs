using System.Collections.Concurrent;
using FighterServer.Network;

namespace FighterServer;

public class GameStateSnapshot
{
    public int P1Health { get; set; }
    public int P2Health { get; set; }
    public float P1X { get; set; }
    public float P1Y { get; set; }
    public float P2X { get; set; }
    public float P2Y { get; set; }
    public bool P1FacingRight { get; set; }
    public bool P2FacingRight { get; set; }
    public bool P1Punching { get; set; }
    public bool P1Kicking { get; set; }
    public bool P1Special { get; set; }
    public bool P2Punching { get; set; }
    public bool P2Kicking { get; set; }
    public bool P2Special { get; set; }
    public bool GameOver { get; set; }
    public int Winner { get; set; }
}

public class GameLoop
{
    private readonly UdpNetworkServer _network;
    private readonly ComboSystem _comboSystem;
    private readonly ReplaySystem _replaySystem;
    private readonly int _tickRate = 60;
    private readonly int _inputDelayFrames = 2;
    private readonly int _maxWaitFrames = 10;

    private int _currentFrame = 0;
    private bool _running = false;
    private Thread? _gameThread;
    private int _waitCounter = 0;

    private readonly ConcurrentDictionary<int, int> _p1Inputs = new();
    private readonly ConcurrentDictionary<int, int> _p2Inputs = new();
    private readonly ConcurrentDictionary<int, bool> _p1Specials = new();
    private readonly ConcurrentDictionary<int, bool> _p2Specials = new();

    private readonly ConcurrentDictionary<int, GameStateSnapshot> _stateSnapshots = new();

    private readonly int _maxInputFrames = 120;

    public int CurrentFrame => _currentFrame;
    public ComboSystem ComboSystem => _comboSystem;
    public UdpNetworkServer Network => _network;
    public ReplaySystem Replay => _replaySystem;

    public GameLoop(UdpNetworkServer network, ComboSystem comboSystem)
    {
        _network = network;
        _comboSystem = comboSystem;
        _replaySystem = new ReplaySystem();

        _network.OnInputReceived += HandleInputReceived;
        _network.OnComboAttempt += HandleComboAttempt;
        _network.OnPlayerJoined += HandlePlayerJoined;
    }

    public void Start()
    {
        if (_running)
            return;

        _running = true;
        _replaySystem.StartRecording();
        _gameThread = new Thread(GameLoopThread)
        {
            IsBackground = true
        };
        _gameThread.Start();

        Console.WriteLine("Game loop started (recording enabled)");
    }

    public void Stop()
    {
        _running = false;
        _replaySystem.StopRecording();
        _gameThread?.Join();
        Console.WriteLine("Game loop stopped");
    }

    public GameStateSnapshot? GetStateSnapshot(int frame)
    {
        _stateSnapshots.TryGetValue(frame, out var snap);
        return snap;
    }

    public void UpdateStateSnapshot(int frame, GameStateSnapshot snapshot)
    {
        _stateSnapshots[frame] = snapshot;

        if (_stateSnapshots.Count > _maxInputFrames)
        {
            int cutoff = frame - _maxInputFrames;
            foreach (var key in _stateSnapshots.Keys.Where(k => k < cutoff).ToList())
            {
                _stateSnapshots.TryRemove(key, out _);
            }
        }
    }

    private void GameLoopThread()
    {
        var tickInterval = TimeSpan.FromSeconds(1.0 / _tickRate);
        var lastTickTime = DateTime.Now;
        var accumulator = TimeSpan.Zero;

        while (_running)
        {
            var now = DateTime.Now;
            var delta = now - lastTickTime;
            lastTickTime = now;
            accumulator += delta;

            while (accumulator >= tickInterval)
            {
                Tick();
                accumulator -= tickInterval;
            }

            Thread.Sleep(1);
        }
    }

    private void Tick()
    {
        if (_network.PlayerCount < 2)
        {
            return;
        }

        int nextFrame = _currentFrame + 1;

        bool p1HasInput = _p1Inputs.ContainsKey(nextFrame) || _network.HasInputForFrame(1, nextFrame);
        bool p2HasInput = _p2Inputs.ContainsKey(nextFrame) || _network.HasInputForFrame(2, nextFrame);

        if (!p1HasInput || !p2HasInput)
        {
            _waitCounter++;
            if (_waitCounter > _maxWaitFrames)
            {
                _waitCounter = 0;
                Console.WriteLine($"  [GameLoop] Input timeout at frame {nextFrame}, using last known inputs");
            }
            else
            {
                return;
            }
        }
        else
        {
            _waitCounter = 0;
        }

        int p1Input = _p1Inputs.ContainsKey(nextFrame) ? _p1Inputs[nextFrame] : _network.GetInput(1, nextFrame);
        int p2Input = _p2Inputs.ContainsKey(nextFrame) ? _p2Inputs[nextFrame] : _network.GetInput(2, nextFrame);

        _comboSystem.ProcessFrameInput(1, nextFrame, p1Input);
        _comboSystem.ProcessFrameInput(2, nextFrame, p2Input);

        bool p1Special = false;
        bool p2Special = false;

        if (_p1Specials.TryRemove(nextFrame, out var s1))
        {
            p1Special = s1;
            _comboSystem.ConsumeSpecialTrigger(1);
        }

        if (_p2Specials.TryRemove(nextFrame, out var s2))
        {
            p2Special = s2;
            _comboSystem.ConsumeSpecialTrigger(2);
        }

        _currentFrame = nextFrame;

        _network.SetFrameInputs(_currentFrame, p1Input, p2Input, p1Special, p2Special);

        var snapshot = _stateSnapshots.TryGetValue(_currentFrame, out var existing)
            ? existing
            : new GameStateSnapshot();

        _replaySystem.RecordFrame(
            _currentFrame,
            p1Input, p2Input,
            p1Special, p2Special,
            snapshot.P1Health, snapshot.P2Health,
            snapshot.P1X, snapshot.P1Y,
            snapshot.P2X, snapshot.P2Y,
            snapshot.P1FacingRight, snapshot.P2FacingRight,
            snapshot.P1Punching, snapshot.P1Kicking, snapshot.P1Special,
            snapshot.P2Punching, snapshot.P2Kicking, snapshot.P2Special,
            snapshot.GameOver, snapshot.Winner);

        CleanupOldInputs();

        if (_currentFrame % 60 == 0)
        {
            Console.WriteLine($"Frame {_currentFrame} - P1: {p1Input}, P2: {p2Input} | Replay: {_replaySystem.RecordedFrames} frames");
        }
    }

    private void HandleInputReceived(int playerId, int frame, int input)
    {
        if (playerId == 1)
        {
            _p1Inputs[frame] = input;
        }
        else if (playerId == 2)
        {
            _p2Inputs[frame] = input;
        }
    }

    private void HandleComboAttempt(int playerId, string comboName)
    {
        bool isValid = _comboSystem.ValidateCombo(playerId, comboName);

        if (isValid)
        {
            int triggerFrame = _currentFrame + _inputDelayFrames;
            if (playerId == 1)
            {
                _p1Specials[triggerFrame] = true;
            }
            else
            {
                _p2Specials[triggerFrame] = true;
            }

            Console.WriteLine($"Player {playerId} triggered combo: {comboName} at frame {triggerFrame}");
        }
        else
        {
            Console.WriteLine($"Player {playerId} attempted invalid combo: {comboName}");
        }
    }

    private void HandlePlayerJoined(int playerId)
    {
        _comboSystem.RegisterPlayer(playerId);
        Console.WriteLine($"Player {playerId} registered with combo system");
    }

    private void CleanupOldInputs()
    {
        if (_currentFrame <= _maxInputFrames)
            return;

        int cutoffFrame = _currentFrame - _maxInputFrames;

        foreach (var key in _p1Inputs.Keys.Where(k => k < cutoffFrame).ToList())
        {
            _p1Inputs.TryRemove(key, out _);
        }

        foreach (var key in _p2Inputs.Keys.Where(k => k < cutoffFrame).ToList())
        {
            _p2Inputs.TryRemove(key, out _);
        }

        foreach (var key in _p1Specials.Keys.Where(k => k < cutoffFrame).ToList())
        {
            _p1Specials.TryRemove(key, out _);
        }

        foreach (var key in _p2Specials.Keys.Where(k => k < cutoffFrame).ToList())
        {
            _p2Specials.TryRemove(key, out _);
        }
    }
}
