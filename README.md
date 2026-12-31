<p align="center"><img src="docs/icon.png" width="96" alt="Remixer icon"></p>
<h1 align="center">Remixer</h1>
<p align="center">The volume mixer Windows should have had.</p>

![Remixer with seven channels, the current song and its cover art](docs/remixer.png)

I wanted a volume mixer I could leave open on my second monitor, where turning a game down doesn't mean digging through Windows settings first. So this is that: a small, dark window with a fader for everything making noise on your PC, your microphone, and whatever song is playing.

It's free, it has no ads or accounts, and it's made for Windows 11.

**[Download the latest version](../../releases/latest)**

## What it does

### Volume

- Every app gets its own fader, mute button and level meter. The meters follow the faders, so you see what you're actually hearing.
- Master and your microphone sit on the left and stay put while the apps scroll.
- Drag a fader, click anywhere along it, or use the mouse wheel for small changes.
- Remixer remembers the volume you gave each app, separately for each output, and puts it back when the app returns. That still works if you've reinstalled a game and Windows has forgotten all about it.
- Solo an app from its right-click menu to mute everything else. Turn it off and the rest go back to how they were.

### Outputs and devices

- Send any app to a different output. Right-click it and pick one under **Output**, so the game can go to your headphones while the music stays on the speakers. Some apps only move after you restart them.
- **Reset all apps** in the same menu puts everything back on the Windows default.
- Click the icon on Master or Microphone to switch your default device.
- Double-click a device's name to call it something sensible. "Headphones" beats "Speakers (2- USB Audio Device)". Only Remixer uses the new name.

### Music

- Title, artist, cover art, a seek bar and the usual buttons, for Spotify, YouTube Music, Apple Music, TIDAL, VLC and most other players that show up in Windows' own media controls.
- The note button opens your music app, or brings YouTube Music to the front if it's already open.
- YouTube Music opens in a window of its own, so it gets its own fader instead of sharing one with the rest of your browser. That works with Brave, Chrome, Edge and Vivaldi. You'll have to sign in there once.
- Apps that are playing something also get a small play/pause button on their own channel.

### Microphone

- One big button shows whether your mic is live (red) or muted (green), and switches it.
- **Ctrl + Alt + M** does the same from anywhere, including in a game.

### Keyboard shortcuts

| Shortcut | What it does |
|---|---|
| Ctrl + Alt + M | Mute or unmute the mic |
| Ctrl + Alt + Page Up | Turn up the app or game you're using |
| Ctrl + Alt + Page Down | Turn it down |

You can change or switch off all three in the settings.

### Making it yours

<img src="docs/portrait.png" align="right" width="300" alt="Remixer in portrait, with the channels as rows">

- Four themes: Near black, Graphite, Midnight and Light.
- Three fader styles: Desk, Slim and Block.
- Landscape for a wide window, or portrait for a narrow one.
- Any colour you like for the faders and the music buttons.
- Double-click a name to rename a channel, or its icon to change the picture.
- Drag channels into the order you want, drag a channel's right edge to make them wider, and hide the ones you never touch.
- Keep it on top of other windows, start it with Windows, or have the X tuck it away in the system tray.

Right-click an empty part of the window for the quick options and any hidden apps. Everything else is behind the cog.

<br clear="right">

![The Midnight theme with Block faders](docs/midnight.png)

![The Light theme with Slim faders](docs/light.png)

<sub>The screenshots use made-up apps and a made-up song. Fonts and icons look slightly different on Windows.</sub>

## Installing it

1. Get `Remixer-x.y.z-Setup.exe` from the [latest release](../../releases/latest) and run it. It doesn't need admin rights.
2. Windows will probably warn you about an unknown publisher. That's because the app isn't signed, and signing certificates cost money. If you're happy to go ahead, choose **More info**, then **Run anyway**. If your PC has Smart App Control switched on, Windows may block it with no way past.

Prefer not to install anything? Take `Remixer-x.y.z-Portable.zip` instead, unzip the whole folder and run `Remixer.exe`.

Don't trust an `.exe` from a stranger? Fair enough. All the code is here, so you can [run it with Python](#running-it-from-the-source) or [build your own](#building-your-own-exe).

It needs 64-bit Windows. I use it on Windows 11. The installer also accepts Windows 10 (version 1809 or newer), but I haven't tried it there.

## Updates

Remixer checks GitHub for a new version when it opens. If there is one, a small window tells you, with a **What's new** button for the patch notes and an **Update** button if you want it. The installed version then downloads the update, closes, updates and opens again with your settings intact. The portable version and the source take you to the download page instead.

Nothing installs unless you press the button. You can switch the check off in the settings, or press **Check for updates** in the About section whenever you like. That check, and downloading an update, are the only times Remixer itself goes online.

## Controlling it with real hardware

Remixer can be run from a **Frontier AlphaTrack**, an old USB controller with one motorised fader. The fader moves by itself to match whichever app you've selected, and its little screen shows the app, the volume and the song.

It's the only controller I own, so it's the only one supported for now. **If you have a different one you'd like to use, [open an issue](../../issues) and tell me what it is, and I'll try to add it.**

It's off by default, under **Settings > Advanced > Hardware controllers**.

<details>
<summary><b>Setting up an AlphaTrack</b></summary>

<br>

Current versions of Windows 11 are likely to block Frontier's own driver from 2009, so don't install it. Remixer uses WinUSB, which is already part of Windows. While it's set up this way, music software won't see the AlphaTrack.

1. Plug it in, switch on **Frontier AlphaTrack** in the settings, and press **Device Manager**.
2. Find the AlphaTrack, probably under **Other devices**. Under **Properties > Details > Hardware Ids** it should say `VID_165B&PID_FAD1`.
3. Right-click it and choose **Update driver > Browse my computer > Let me pick from a list > Universal Serial Bus devices > WinUsb Device**. Accept the compatibility warning if you get one.
4. Back in Remixer, press **Finish setup** if it's there, and say yes to Windows.
5. Unplug the AlphaTrack and plug it back into the same USB port. A different port may need these steps again.

To undo it, right-click the AlphaTrack in Device Manager, choose **Uninstall device**, and unplug it.

</details>

<details>
<summary><b>What the AlphaTrack's controls do</b></summary>

<br>

| Control | What it does |
|---|---|
| Fader | Volume of the selected channel |
| Track left and right, or the left knob | Select a channel |
| Press the left knob, or Mute | Mute the selected channel |
| Middle knob | Master volume, press to mute |
| Right knob | Move through the song, press to play or pause |
| Touch strip | Slide to a place in the song |
| Solo | Mute every other app |
| F1 to F4 | Jump to your first four apps |
| Loop | Jump to Master, press again to go back |
| Flip | Jump to the microphone, press again to go back |
| Auto | Jump to the app that's playing music |
| Rewind, forward, stop, play | Previous, next, pause, play or pause |
| Rec | Mute or unmute the mic |

</details>

## Running it from the source

You need 64-bit [Python](https://www.python.org/downloads/) 3.10 or newer. I'd go for 3.12, which is what the release is built with. Download this repository (**Code > Download ZIP**), open a terminal in the folder, and run:

```
python -m pip install -r requirements.txt
python remixer.pyw
```

After that you can just double-click `remixer.pyw`.

If you change something, `python -m pip install pytest` and then `python -m pytest` runs the tests. They use a pretend Windows, so your real volumes and settings are left alone.

## Building your own exe

Download the repository and double-click `build.bat`. It fetches the packages it needs into a folder of its own, then builds the app. Give it a few minutes.

You'll find the result in `packaging\made\output`. You always get the portable zip. If you'd like the installer too, install [Inno Setup](https://jrsoftware.org/isdl.php) 6.6 or newer first.

One honest note: the releases are built on Linux with Wine, a Windows compatibility layer. `build.bat` has been tested there too, but not yet on a normal Windows PC. If it trips up on yours, please [open an issue](../../issues) with what it said.

## Where your settings live

Everything is in `%LOCALAPPDATA%\Remixer`, or press **Open folder** in the settings. To move to another PC, copy that folder and use **Import** there.

Uninstalling asks whether to delete your settings too. If you opened YouTube Music from Remixer, its browser profile stays behind in `%LOCALAPPDATA%\MixerMusic` (with the browser's name on the end if it isn't Brave). That folder holds your sign-in, so delete it yourself if you want it gone.

## If something goes wrong

- **An app isn't showing.** It only appears once it has made a sound. Also check you haven't hidden it: right-click an empty part of the window.
- **A whole browser moves together.** Windows only gives each browser one volume, so its tabs share a fader. YouTube Music is the exception, if you open it from Remixer.
- **Anything else.** [Open an issue](../../issues) and say what happened. If you're using the installed or portable version, `log.txt` in the settings folder helps a lot. Have a quick look through it before you post it.

## Credits

Made by Eric Hurley. AI tools were used in the development of this app.

It's built on [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter), [pycaw](https://github.com/AndreMiras/pycaw), [comtypes](https://github.com/enthought/comtypes), [Pillow](https://github.com/python-pillow/Pillow), [psutil](https://github.com/giampaolo/psutil), [pywin32](https://github.com/mhammond/pywin32), [PyWinRT](https://github.com/pywinrt/pywinrt), [sounddevice](https://github.com/spatialaudio/python-sounddevice) and [PortAudio](https://github.com/PortAudio/portaudio). [EarTrumpet](https://github.com/File-New-Project/EarTrumpet) showed how to move an app to another output.

Remixer isn't connected to Microsoft, Frontier Design or any of the music services mentioned here.

## Licence

[MIT](LICENSE). Use it, change it and share it, as long as you keep the credit.
