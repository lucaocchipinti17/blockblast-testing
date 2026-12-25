# Blockblast Testing for Mac

Run the continuous solver on a Mac with a connected iPhone. The Mac reads the board and moves the pieces on the phone. **Start sends real touches to the iPhone.** Keep your authorized test game in front until you stop the solver.

**[Download the ZIP](https://github.com/lucaocchipinti17/blockblast-testing/archive/refs/heads/main.zip)** · Sign in to GitHub with the account that received the invitation. You can also choose **Code → Download ZIP** above.

## What you need

- A Mac, an internet connection and permission to install software. The tested setup uses Apple silicon and Python 3.12.
- One iPhone with a data cable. The phone must support Developer Mode. The original test phone ran iOS 18.6.2. Other screen sizes scale automatically, but different game layouts or iOS versions may behave differently.
- The compatible 8 × 8 test game already on the phone. This download contains the Mac solver only.

## First time on this Mac

1. **Unzip the download.** Double-click the ZIP in Downloads. Move the entire folder to a permanent spot, such as Documents. Keep the files together.
2. **Install Python.** Open [Python 3.12.10 for Mac](https://www.python.org/downloads/release/python-31210/#files). Under **Files**, click **macOS 64-bit universal2 installer**. Open the downloaded package and follow the prompts. In Applications → Python 3.12, double-click **Install Certificates.command** once.
3. **Open Start.command** inside the unzipped folder. A Terminal window opens. Leave it open. If Apple asks to install Command Line Tools, click **Install**, wait for it to finish and open **Start.command** again. The first download can take several minutes.
4. **Connect one iPhone.** Unlock it. If prompted on the Mac, allow the connection. In Finder, click your iPhone under **Locations**, then **Trust**. Tap **Trust** on the phone and enter your passcode there.
5. **Turn on Developer Mode** on your own test phone if it is off. Go to **Settings → Privacy & Security → Developer Mode**. Read the warning, switch it on, restart and confirm **Turn On**. Unlock the phone again. If the setting is missing, see [Apple’s instructions for pairing with Xcode](https://developer.apple.com/documentation/xcode/enabling-developer-mode-on-a-device). Developer Mode reduces device security. You can turn it off when you finish testing.
6. **Prepare the phone.** When Terminal asks whether to prepare it, press **Return**. This loads Apple’s developer support files. You may need to repeat this after restarting or updating the phone.

## Run a game

1. Open the test game on the phone. Hold it upright with the board and one, two or three pieces visible. Wait until any opening animation disappears.
2. Click **Start** in the Mac solver window. The board and piece grids appear and the solver starts moving pieces automatically. Stay with the phone. The solver cannot tell which app is open.
3. Click **Stop** or press **Escape** in the solver window before switching apps or unplugging the cable. Wait for the current touch to finish.

**Next time**, connect the unlocked phone and double-click **Start.command**. Press Return to prepare it again, or type **S** and press Return if it is already prepared. Open the test game and click **Start**.

## Troubleshooting

| What you see | What to do |
| --- | --- |
| GitHub says “Page not found” | Accept the invitation and sign in with the invited account. |
| macOS blocks Start.command | Verify that you trust this download. After trying to open it, follow [Apple’s instructions for opening a trusted app](https://support.apple.com/guide/mac-help/open-a-mac-app-from-an-unknown-developer-mh40616/mac). Leave system-wide security settings enabled. |
| No iPhone detected | Unlock the phone and check that it appears in Finder. Try a direct USB port and a cable that transfers data. Disconnect other iPhones. |
| Developer image or setup error | Check internet access, Trust and Developer Mode. Reopen Start.command and press Return to prepare the phone. |
| The pieces or board look wrong | Click Stop. Check the game is upright, unobstructed and settled. Click Start to read the current board again. |
| The connection drops | Keep the game open while the solver reconnects. If it pauses, check the board and click Start. A partially empty tray is fine. |
| Installation still fails | Download a fresh copy, unzip it in a writable folder and retry. Share the final error message with the person who invited you. Hide personal information first. |

The board shown after each move is a prediction. A failed placement can trigger a fresh board read and a new plan. Manual restarts reset the score and streak estimates. Screenshots are processed locally. The folder can contain local movement and connection logs, so share the original GitHub download link instead of your working folder.
