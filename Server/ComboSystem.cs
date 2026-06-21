namespace FighterServer;

public static class InputBits
{
    public const int Up = 1 << 0;
    public const int Down = 1 << 1;
    public const int Left = 1 << 2;
    public const int Right = 1 << 3;
    public const int Punch = 1 << 4;
    public const int Kick = 1 << 5;

    public const int DirectionMask = Up | Down | Left | Right;
    public const int AttackMask = Punch | Kick;

    public static string ToString(int bits)
    {
        var parts = new List<string>();
        if ((bits & Up) != 0) parts.Add("↑");
        if ((bits & Down) != 0) parts.Add("↓");
        if ((bits & Left) != 0) parts.Add("←");
        if ((bits & Right) != 0) parts.Add("→");
        if ((bits & Punch) != 0) parts.Add("P");
        if ((bits & Kick) != 0) parts.Add("K");
        return parts.Count == 0 ? "-" : string.Join("+", parts);
    }
}

public struct PressEvent
{
    public int Frame;
    public int ButtonsPressed;
    public int FullState;
}

public class ComboDefinition
{
    public string Name { get; set; } = string.Empty;
    public List<int> Sequence { get; set; } = new();
    public int MaxFrameWindow { get; set; } = 7;
    public int MaxStepGap { get; set; } = 4;
    public int Damage { get; set; } = 25;
    public int RequiredAttackIndex { get; set; } = -1;
}

public class ComboSystem
{
    private readonly Dictionary<int, List<PressEvent>> _pressHistory = new();
    private readonly Dictionary<int, int> _lastInputState = new();
    private readonly Dictionary<int, int> _specialCooldown = new();
    private readonly Dictionary<int, bool> _specialTriggered = new();

    private readonly int _cooldownFrames = 60;
    private readonly int _maxHistorySize = 180;

    public List<ComboDefinition> ComboDefinitions { get; private set; } = new();

    public ComboSystem()
    {
        InitializeDefaultCombos();
    }

    private void InitializeDefaultCombos()
    {
        ComboDefinitions.Add(new ComboDefinition
        {
            Name = "hadouken",
            Sequence = new List<int>
            {
                InputBits.Down,
                InputBits.Down | InputBits.Right,
                InputBits.Right,
                InputBits.Punch
            },
            MaxFrameWindow = 7,
            MaxStepGap = 3,
            Damage = 25,
            RequiredAttackIndex = 3
        });

        ComboDefinitions.Add(new ComboDefinition
        {
            Name = "shoryuken",
            Sequence = new List<int>
            {
                InputBits.Right,
                InputBits.Down,
                InputBits.Down | InputBits.Right,
                InputBits.Punch
            },
            MaxFrameWindow = 7,
            MaxStepGap = 3,
            Damage = 35,
            RequiredAttackIndex = 3
        });

        ComboDefinitions.Add(new ComboDefinition
        {
            Name = "tatsumaki",
            Sequence = new List<int>
            {
                InputBits.Down,
                InputBits.Down | InputBits.Left,
                InputBits.Left,
                InputBits.Kick
            },
            MaxFrameWindow = 7,
            MaxStepGap = 3,
            Damage = 20,
            RequiredAttackIndex = 3
        });
    }

    public void RegisterPlayer(int playerId)
    {
        _pressHistory[playerId] = new List<PressEvent>();
        _lastInputState[playerId] = 0;
        _specialCooldown[playerId] = 0;
        _specialTriggered[playerId] = false;
    }

    public void ProcessFrameInput(int playerId, int frame, int inputInt)
    {
        if (!_pressHistory.ContainsKey(playerId))
            RegisterPlayer(playerId);

        if (_specialCooldown[playerId] > 0)
            _specialCooldown[playerId]--;

        int lastState = _lastInputState[playerId];

        int newlyPressed = inputInt & ~lastState;

        if (newlyPressed != 0)
        {
            var evt = new PressEvent
            {
                Frame = frame,
                ButtonsPressed = newlyPressed,
                FullState = inputInt
            };

            _pressHistory[playerId].Add(evt);

            if (_pressHistory[playerId].Count > _maxHistorySize)
            {
                int removeCount = _pressHistory[playerId].Count - _maxHistorySize;
                _pressHistory[playerId].RemoveRange(0, removeCount);
            }
        }

        _lastInputState[playerId] = inputInt;
    }

    public bool ValidateCombo(int playerId, string comboName)
    {
        if (!_pressHistory.ContainsKey(playerId))
            return false;

        if (_specialCooldown[playerId] > 0)
            return false;

        if (_specialTriggered[playerId])
            return false;

        var combo = ComboDefinitions.FirstOrDefault(c =>
            c.Name.Equals(comboName, StringComparison.OrdinalIgnoreCase));

        if (combo == null)
            return false;

        var history = _pressHistory[playerId];
        if (history.Count < combo.Sequence.Count)
            return false;

        bool matched = CheckSequenceMatch(history, combo);

        if (matched)
        {
            _specialTriggered[playerId] = true;
            _specialCooldown[playerId] = _cooldownFrames;
            Console.WriteLine($"  [ComboSystem] Validated: {comboName} for P{playerId}");
        }

        return matched;
    }

    private bool CheckSequenceMatch(List<PressEvent> history, ComboDefinition combo)
    {
        int seqLen = combo.Sequence.Count;
        int eventCount = history.Count;

        if (eventCount < seqLen)
            return false;

        for (int start = eventCount - seqLen; start >= 0; start--)
        {
            bool allMatch = true;

            for (int i = 0; i < seqLen; i++)
            {
                var evt = history[start + i];
                int expected = combo.Sequence[i];

                if (!MatchesPress(evt, expected))
                {
                    allMatch = false;
                    break;
                }
            }

            if (!allMatch)
                continue;

            int totalWindow = history[start + seqLen - 1].Frame - history[start].Frame;
            if (totalWindow > combo.MaxFrameWindow)
                continue;

            bool stepGapsValid = true;
            for (int i = 1; i < seqLen; i++)
            {
                int stepGap = history[start + i].Frame - history[start + i - 1].Frame;
                if (stepGap > combo.MaxStepGap)
                {
                    stepGapsValid = false;
                    break;
                }
            }

            if (!stepGapsValid)
                continue;

            if (combo.RequiredAttackIndex >= 0 && combo.RequiredAttackIndex < seqLen)
            {
                var attackEvt = history[start + combo.RequiredAttackIndex];
                int attackExpected = combo.Sequence[combo.RequiredAttackIndex];
                bool hasAttack = (attackEvt.ButtonsPressed & InputBits.AttackMask) != 0;
                bool attackMatches = (attackEvt.ButtonsPressed & attackExpected & InputBits.AttackMask) != 0;
                if (!hasAttack || !attackMatches)
                    continue;

                int directionOnlyBefore = 0;
                for (int i = 0; i < combo.RequiredAttackIndex; i++)
                {
                    var prevEvt = history[start + i];
                    if ((prevEvt.ButtonsPressed & InputBits.DirectionMask) != 0 &&
                        (prevEvt.ButtonsPressed & InputBits.AttackMask) == 0)
                    {
                        directionOnlyBefore++;
                    }
                }

                if (directionOnlyBefore < combo.RequiredAttackIndex)
                    continue;
            }

            return true;
        }

        return false;
    }

    private bool MatchesPress(PressEvent evt, int expected)
    {
        bool isDirection = (expected & InputBits.DirectionMask) != 0;
        bool isAttack = (expected & InputBits.AttackMask) != 0;

        if (isDirection && isAttack)
        {
            return (evt.ButtonsPressed & expected) == expected;
        }
        else if (isDirection)
        {
            int pressedDirs = evt.ButtonsPressed & InputBits.DirectionMask;
            return (pressedDirs & expected) == expected;
        }
        else if (isAttack)
        {
            return (evt.ButtonsPressed & expected) != 0;
        }

        return false;
    }

    public bool ConsumeSpecialTrigger(int playerId)
    {
        if (!_specialTriggered.ContainsKey(playerId))
            return false;

        bool triggered = _specialTriggered[playerId];
        if (triggered)
        {
            _specialTriggered[playerId] = false;
        }
        return triggered;
    }

    public int GetSpecialCooldown(int playerId)
    {
        if (!_specialCooldown.ContainsKey(playerId))
            return 0;
        return _specialCooldown[playerId];
    }

    public List<string> DetectCombos(int playerId)
    {
        var detected = new List<string>();

        foreach (var combo in ComboDefinitions)
        {
            if (ValidateCombo(playerId, combo.Name))
            {
                detected.Add(combo.Name);
            }
        }

        return detected;
    }
}
