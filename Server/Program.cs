using FighterServer;
using FighterServer.Network;

Console.WriteLine("=== Fighter Lockstep Server ===");
Console.WriteLine();

int port = 8888;
if (args.Length > 0 && int.TryParse(args[0], out int customPort))
{
    port = customPort;
}

var networkServer = new UdpNetworkServer(port);
var comboSystem = new ComboSystem();
var gameLoop = new GameLoop(networkServer, comboSystem);

networkServer.Start();
gameLoop.Start();

Console.WriteLine($"Server running on port {port}");
Console.WriteLine("Waiting for players...");
Console.WriteLine("Type 'status' for info, 'quit' to exit");
Console.WriteLine();

bool running = true;
while (running)
{
    var line = Console.ReadLine();
    if (line == null) continue;

    var cmd = line.Trim().ToLowerInvariant();
    switch (cmd)
    {
        case "quit":
        case "exit":
            running = false;
            break;
        case "status":
            PrintStatus(networkServer, gameLoop);
            break;
        case "combos":
            PrintCombos(comboSystem);
            break;
        case "help":
            PrintHelp();
            break;
        default:
            Console.WriteLine($"Unknown command: {cmd}. Type 'help' for available commands.");
            break;
    }
}

Console.WriteLine("Shutting down server...");
gameLoop.Stop();
networkServer.Stop();
Console.WriteLine("Server stopped.");

static void PrintStatus(UdpNetworkServer network, GameLoop gameLoop)
{
    Console.WriteLine();
    Console.WriteLine("--- Server Status ---");
    Console.WriteLine($"Current Frame: {gameLoop.CurrentFrame}");
    Console.WriteLine($"Players Connected: {network.PlayerCount}");

    foreach (var player in network.GetAllPlayers())
    {
        Console.WriteLine($"  Player {player.PlayerId}: {player.EndPoint} | Last Frame: {player.LastSeenFrame}");
    }

    Console.WriteLine($"P1 Special CD: {gameLoop.ComboSystem.GetSpecialCooldown(1)}");
    Console.WriteLine($"P2 Special CD: {gameLoop.ComboSystem.GetSpecialCooldown(2)}");
    Console.WriteLine("---------------------");
    Console.WriteLine();
}

static void PrintCombos(ComboSystem comboSystem)
{
    Console.WriteLine();
    Console.WriteLine("--- Available Combos ---");
    foreach (var combo in comboSystem.ComboDefinitions)
    {
        var seqNames = combo.Sequence.Select(b => InputBits.ToString(b));
        Console.WriteLine($"  {combo.Name}: {string.Join(" → ", seqNames)}");
        Console.WriteLine($"    Window: {combo.MaxFrameWindow} frames | Damage: {combo.Damage}");
    }
    Console.WriteLine("------------------------");
    Console.WriteLine();
}

static void PrintHelp()
{
    Console.WriteLine();
    Console.WriteLine("--- Commands ---");
    Console.WriteLine("  status  - Show server and player status");
    Console.WriteLine("  combos  - List available combo definitions");
    Console.WriteLine("  quit    - Shutdown the server");
    Console.WriteLine("  help    - Show this help");
    Console.WriteLine("----------------");
    Console.WriteLine();
}
