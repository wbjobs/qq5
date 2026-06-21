using System.Text.Json;

namespace FighterServer;

public class ReplayFrameData
{
    public int Frame { get; set; }
    public int P1Input { get; set; }
    public int P2Input { get; set; }
    public bool P1Special { get; set; }
    public bool P2Special { get; set; }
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
    public bool P1SpecialAttacking { get; set; }
    public bool P2Punching { get; set; }
    public bool P2Kicking { get; set; }
    public bool P2SpecialAttacking { get; set; }
    public bool GameOver { get; set; }
    public int Winner { get; set; }
}

public class ReplayHeader
{
    public string Version { get; set; } = "1.0";
    public DateTime RecordTime { get; set; } = DateTime.Now;
    public int TotalFrames { get; set; }
    public int TickRate { get; set; } = 60;
    public int ScreenWidth { get; set; } = 960;
    public int ScreenHeight { get; set; } = 540;
    public int GroundY { get; set; } = 460;
    public int MaxHealth { get; set; } = 100;
}

public class ReplayFile
{
    public ReplayHeader Header { get; set; } = new();
    public List<ReplayFrameData> Frames { get; set; } = new();
}

public class ReplaySystem
{
    private readonly List<ReplayFrameData> _frames = new();
    private readonly string _outputDirectory;
    private bool _recording = false;
    private string? _currentFilePath;

    public bool IsRecording => _recording;
    public int RecordedFrames => _frames.Count;
    public string? CurrentFilePath => _currentFilePath;

    public ReplaySystem(string? outputDirectory = null)
    {
        _outputDirectory = outputDirectory ?? Path.Combine(Directory.GetCurrentDirectory(), "replays");
        Directory.CreateDirectory(_outputDirectory);
    }

    public void StartRecording()
    {
        _frames.Clear();
        _recording = true;
        Console.WriteLine($"[Replay] Recording started");
    }

    public void StopRecording()
    {
        if (!_recording)
            return;

        _recording = false;

        if (_frames.Count == 0)
        {
            Console.WriteLine("[Replay] No frames recorded, skipping save");
            return;
        }

        SaveToFile();
    }

    public void RecordFrame(
        int frame,
        int p1Input, int p2Input,
        bool p1Special, bool p2Special,
        int p1Health, int p2Health,
        float p1X, float p1Y,
        float p2X, float p2Y,
        bool p1FacingRight, bool p2FacingRight,
        bool p1Punching, bool p1Kicking, bool p1SpecialAttacking,
        bool p2Punching, bool p2Kicking, bool p2SpecialAttacking,
        bool gameOver, int winner)
    {
        if (!_recording)
            return;

        var frameData = new ReplayFrameData
        {
            Frame = frame,
            P1Input = p1Input,
            P2Input = p2Input,
            P1Special = p1Special,
            P2Special = p2Special,
            P1Health = p1Health,
            P2Health = p2Health,
            P1X = p1X,
            P1Y = p1Y,
            P2X = p2X,
            P2Y = p2Y,
            P1FacingRight = p1FacingRight,
            P2FacingRight = p2FacingRight,
            P1Punching = p1Punching,
            P1Kicking = p1Kicking,
            P1SpecialAttacking = p1SpecialAttacking,
            P2Punching = p2Punching,
            P2Kicking = p2Kicking,
            P2SpecialAttacking = p2SpecialAttacking,
            GameOver = gameOver,
            Winner = winner
        };

        _frames.Add(frameData);
    }

    public void SaveToFile()
    {
        var timestamp = DateTime.Now.ToString("yyyyMMdd_HHmmss");
        var filename = $"replay_{timestamp}.json";
        _currentFilePath = Path.Combine(_outputDirectory, filename);

        var replayFile = new ReplayFile
        {
            Header = new ReplayHeader
            {
                TotalFrames = _frames.Count
            },
            Frames = _frames
        };

        var options = new JsonSerializerOptions
        {
            WriteIndented = false
        };

        var json = JsonSerializer.Serialize(replayFile, options);
        File.WriteAllText(_currentFilePath, json);

        var sizeKB = new FileInfo(_currentFilePath).Length / 1024;
        Console.WriteLine($"[Replay] Saved {_frames.Count} frames to {_currentFilePath} ({sizeKB} KB)");
    }

    public static ReplayFile LoadFromFile(string filePath)
    {
        var json = File.ReadAllText(filePath);
        var options = new JsonSerializerOptions
        {
            PropertyNameCaseInsensitive = true
        };
        return JsonSerializer.Deserialize<ReplayFile>(json, options)
            ?? throw new InvalidDataException("Failed to parse replay file");
    }

    public void Clear()
    {
        _frames.Clear();
    }
}
