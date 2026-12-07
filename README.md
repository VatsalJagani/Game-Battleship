# Battleship

Two-player Battleship over the network. One small server pairs players; each player runs the desktop client.

![A game in progress](docs/screenshots/playing.png)

## Play

Needs Python 3.10 or newer with Tk (included with the python.org installers; on Debian or Ubuntu, `sudo apt install python3-tk`). No other packages.

1. Start the server:

   ```
   python -m battleship.server --port 5050
   ```

   It listens on this computer only. To play across your network, add `--host 0.0.0.0` and use the computer's IP address below.

2. Each player opens the client:

   ```
   python -m battleship.client 127.0.0.1 5050
   ```

The first two players to connect play each other. The server can run many games at once.

## Rules

- Place three ships, across or down, without overlapping:
  - **Destroyer:** 4 cells
  - **Equalizer:** 3 cells
  - **Tiger of the Ocean:** 2 cells
- Click a cell on the enemy board to fire. A hit lets you fire again; a miss passes the turn.
- Sink all three enemy ships to win.

**Controls:** click your board to place ships, **R** or **Rotate** turns the next ship, **Reset** clears your board, **Ready** locks your fleet in. After a game, **Play again** finds a new opponent.

![Placing ships](docs/screenshots/placing.png)

## How it works

| File | What it does |
| --- | --- |
| `battleship/game.py` | Rules: fleet checks, shots, turns, winner |
| `battleship/server.py` | Pairs players and runs each match on its own thread |
| `battleship/protocol.py` | One JSON message per line over TCP |
| `battleship/model.py` | Client state, separate from the window so it can be tested |
| `battleship/client.py` | The Tk window |

The server checks every move: fleets must follow the rules, players can only fire on their turn, and a cell can only be hit once. If a player leaves, the other player is told straight away.

The original 2017 design notes are in `docs/`.

## Develop

```
pip install pytest ruff
pytest                 # GUI tests are skipped without a display
xvfb-run -a pytest     # Linux: include the GUI tests
ruff check . && ruff format --check .
```
