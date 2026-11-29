# DealersFlow.AI

Final year project (BSSE, GIFT University, supervisor Sir Faheem Rafique). A CRM for Lahore
property dealers who run their business on WhatsApp: voice notes and group messages go in,
clean leads, price ranges, matches and ready-to-send replies come out. Nothing is sent
automatically: the dealer always presses send.

Team: Syed Muhammad Waleed Shah, Rehan Abid, Rehman Zahid, Umer Afeef. This repo always holds the current state of the project
(updated every week, see `.df-export` for which week).

## run it

Windows: double-click **RUN_ME.bat**. The first run sets everything up by itself (uv, Python,
packages, frontend packages; asks before installing Node or FFmpeg if they're missing), then
starts the API on :8000 and the dashboard on :3000.

**RUN_TESTS.bat** runs all tests, typechecks the frontend, boots everything and checks it in a
headless browser.

No NVIDIA GPU? Nothing to do: it skips the GPU packages and picks models that fit your PC
(`DF_MODEL_MODE=auto`). For cloud mode put your own Gemini key in `.env`
(copy `.env.example`). The dashboard shows which mode it picked and why.

## docs
- `PLAN.md` the 32-week plan
- `ARCHITECTURE.md` how the parts fit together
- `DECISIONS.md` why things are built the way they are
