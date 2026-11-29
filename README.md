# MicroOS Chess

An independent touchscreen chess client for the ELEGOO ESP32 display (ILI9341, XPT2046 touch, microSD), with a Python host and a phone-friendly LAN client. An experimental branch of the MicroOS project, maintained in its own repository.

## Current prototype

- Native 320 x 240 chess board, incremental redraws and 2x supersampled Cburnett graphics.
- Standalone lightweight chess opponent; optional Stockfish practice with four difficulty levels and hints.
- Lichess daily puzzles; a separate Board API transport and online state machine (mock-tested, **not yet connected to live matchmaking**).
- Local two-device play: gadget is White, phone browser is Black; host validates moves and persists game state and PGN history.
- Competitive mode design excludes engine assistance, hints and undo; online board state follows authoritative server events.
- Chess.com connected-board integration is a planned feature, subject to developer approval. This project is not affiliated with or endorsed by Chess.com or Lichess.

## Layout

- `native/`: PlatformIO firmware, SD assets and legacy USB bridge.
- `v3/`: persistent state, LAN server, Lichess client, unit tests and responsive web client.
- `chess_teacher.py`: local practice and puzzle logic.

## Setup (Windows prototype)

1. Create a Python virtual environment and install `requirements.txt`. Install an official Stockfish binary separately from https://stockfishchess.org/download/ and set `MICROOS_STOCKFISH` to its executable path. No Stockfish binary is bundled.
2. Install PlatformIO. Build with `pio run -d native`. The firmware targets the ELEGOO ESP32 wiring in `native/platformio.ini` and `native/src/main.cpp`; verify your hardware before flashing. Back up your existing flash and use the correct board/partition. Do not flash unrelated boards.
3. Put `native/assets/CBURNETT.RG2` on the SD card at `/CHESS/CBURNETT.RG2`, or use `python native/upload_sd_assets.py` while the correct firmware is running and the USB bridge is stopped.
4. Set `CHESS_SERIAL_PORT` to the display's serial port. Set `CHESS_LAN_IP` to your computer's private LAN IPv4 address (default is loopback). Run `python v3/lan_host.py`. The host serves port 8877. If needed, allow inbound TCP 8877 only on your private LAN; do not expose it to the Internet.
5. Select **Local vs phone** on the gadget, open `http://<LAN-IP>:8877/` in the phone browser, and enter the gadget pairing code.

The LAN protocol is intended for a trusted private network, not public deployment. Account credentials are not included. The application is a prototype; live third-party multiplayer, richer profiles, and Chess.com integration remain future work.

## Tests

With dependencies installed, run:

```sh
python v3/test_core.py
python v3/test_lan.py
python v3/test_lichess_client.py
python native/pace_test.py
```

The timing test requires Stockfish. Firmware chess rules can be tested using a C++11 compiler with `native/rules_test.cpp`.

## Third-party credits

Cburnett chess artwork: Colin M. L. Burnett, sourced from [Lichess](https://github.com/lichess-org/lila/tree/master/public/piece/cburnett); Lichess lists GPL-2.0-or-later. Original SVGs and raster derivatives are included with attribution. See [upstream notices](https://github.com/lichess-org/lila/blob/master/COPYING.md). Stockfish and python-chess are separately maintained GPL software. Other dependencies are installed separately under their respective licenses.

Project source is published under GPL-3.0-or-later. No personal game records, runtime database, flash dumps, private Hermes source, credentials, or executable distributions are included.
