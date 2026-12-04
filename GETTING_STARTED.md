# Getting started

This guide takes you from "I just downloaded this" to "I exported my first Short". No programming needed. You need a
Mac (Apple Silicon is best), an internet connection and about 5 GB of free disk space.

## 1. Before you start

You need three free tools. If any is missing the app offers to install it for you (it asks first):

- **Homebrew**, the Mac package manager. If you don't have it, paste this into Terminal once:
  `/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"`
- **ffmpeg** (video engine), **Python 3.11+** and **Node.js 20+**. These are installed through Homebrew when needed.

To open Terminal: press Cmd + Space, type "Terminal", press Enter.

## 2. Start the app (one command)

In Terminal, go to the project folder and run:

```bash
cd path/to/shortcut-clips
./run.sh
ollama serve
```

Or, in Finder, **double-click `Shortcut Clips.command`**. If macOS says it "cannot be opened", right-click the file,
choose **Open**, then **Open** again (you only do this once).

### What you'll see the first time

The script prints numbered steps with green check marks:

| Step | What happens | About how long |
|---|---|---|
| 1 Checking your Mac | looks for ffmpeg, Python, Node (asks before installing anything) | seconds |
| 2 Python environment | creates `.venv` and installs packages | 1-3 minutes |
| 3 Web app dependencies | installs the web app's packages | about 1 minute |
| 4 Settings file | creates `.env` for your API keys | instant |
| 5 AI models | downloads the speech model (about 0.5 GB) and a small face-detection model | 1-5 minutes, once |
| 6 Starting | builds the web app, starts both servers | about 1 minute the first time |
| 7 Ready | opens http://localhost:3000 in your browser | |

Next time, `./run.sh` skips everything that is already done and is ready in a few seconds. If a step fails, the message
tells you what went wrong and the one line that fixes it.

Leave the Terminal window open while you use the app. **Press Ctrl-C in that window to stop.**

## 3. The Setup page

Click **Setup** in the left sidebar. It is a checklist of everything the app needs:

- **Video engine (ffmpeg)**, **YouTube downloader**, **Speech-to-text model**, **Face detection model**, **Bundled
  music**: these should be green. If one isn't, press its button (Download, Update, Generate).
- **AI providers**: you only need one of them. See the next section. Basic needs nothing and is always ready.

If a YouTube download ever fails with an odd error, come back here and press **Update** next to the YouTube
downloader. YouTube changes often and the downloader needs updating every few weeks.

## 4. Choose how the AI picks your clips

Go to **Settings > AI providers**, click a card to see its settings, press **Test connection**, and optionally
**Make default**.

| Option | Best for | How to set it up |
|---|---|---|
| **Basic (no AI)** | trying the app, no accounts | nothing to do. Picks moments by loudness and keywords; titles come from templates. |
| **Local (Ollama)** | free and private, a bit slow | Install Ollama from https://ollama.com/download, open it once, then on the Setup page press **Download** next to `qwen2.5:7b` (4.7 GB). |
| **Claude (your Claude plan)** | no API key, good quality | If you use the Claude Code extension in VS Code, it is found automatically: just press **Test**. Otherwise install Claude Code (`npm install -g @anthropic-ai/claude-code`), run `claude` once in Terminal and sign in with your Claude account, then press **Test**. It counts toward your Claude plan's usage limits. |
| **Claude API** | best quality, pay per use | Create a key at https://console.anthropic.com/ , paste it into the card, press Test. |
| **OpenAI API** | pay per use | Create a key at https://platform.openai.com/api-keys (this is separate from a ChatGPT Plus subscription), paste it, Test. |
| **Gemini API** | free tier | Get a free key at https://aistudio.google.com/apikey , paste it, Test. |

Keys are saved in the `.env` file in this folder and are never displayed again. Cloud options receive only the
transcript text and the video title, never the video itself.

## 5. Make your first clips

1. Click **New clip**, paste a YouTube link (try a talk or podcast; gameplay works too).
2. Paste a public video link from a platform supported by yt-dlp, then choose **Clips**, **Mashup**, or **Split** from the dropdown. Split divides the full video into the requested number of equal parts and overlays the video title and part number for the first 3 seconds.
3. Watch the progress. Two bars run at the same time (download and transcription). A 15-minute video takes roughly one
   to two minutes with Basic, plus a little extra for cloud AI or several minutes for a local model.
4. Clips mode opens the **suggestions grid**: clips ranked by score, each with a title, hashtags and a short reason.
   Hover a card for a preview. Don't like the picks? Use **Re-pick with...** to try another AI provider.
   Mashup mode instead opens one downloadable video made from plain cuts of the selected moments.

## 6. Edit a clip

Click a clip to open the editor.

- **Left tool bar**: Captions (pick one of 8 templates), Brand (handle and logo), Music, Text, Stickers, Layout
  (aspect ratio and face tracking), Effects, Audio (remove silences and "ums"), Trim, SEO, and Thumbnail.
- **Thumbnail**: Generate six frame suggestions and choose one. View or download the selected frame, then copy or
  download a prompt to use with ChatGPT or Gemini. Or generate an image in the app with your configured OpenAI or
  Gemini API key. The selected frame and prompt are sent to that provider, and image-generation charges may apply.
- **Middle**: the live preview. Drag captions, text and stickers to move them.
- **Right**: the transcript. Click a word to jump there, Shift-click to set the clip start, Alt-click to set the end,
  double-click to fix a word.
- **Undo / Redo / Reset** buttons at the top of each panel undo or redo your last change in that section, or restore
  its defaults (Reset always asks first, and can itself be undone).
- **Prev / Next** at the top switch to another clip of the same project. Changes save automatically.

## 7. Export and post

1. Press **Export** (top right), choose 720p or 1080p. It renders in the background; open **Exports** to watch it.
2. In **Exports**, download the MP4 (and the SRT subtitles if you want them).
3. Use the copy buttons for the **title, description, hashtags and tags** and paste them into YouTube Shorts, TikTok or
   Instagram when you upload. The app does not post for you.

To export many clips at once, tick them on the suggestions grid and use the bulk export bar.

## 8. Stopping and updating

- **Stop**: press Ctrl-C in the Terminal window, or run `./run.sh --stop` from another window. Your projects and exports
  stay in the `data/` folder.
- **Start again**: `./run.sh` (or double-click the `.command` file).
- **Check what's running**: `./run.sh --status`.
- **Update the app**: `./run.sh --update` (pulls the latest code and refreshes packages).
- **Logs** if something misbehaves: `data/logs/worker.log` and `data/logs/web.log`.

## FAQ

**Is it free?** The app is. Basic and local Ollama cost nothing. Cloud AI providers may charge, except Gemini's free
tier and your own Claude plan.

**Does it upload my videos?** No. Videos stay on your Mac. Only transcript text goes to a cloud AI, and only if you
choose one.

**The first clip took long.** The first run downloads the speech model once. After that transcription is fast (a
15-minute video in under a minute on Apple Silicon).

**Can I use my own music, logo or B-roll?** Yes: open **Library** and upload them. Three generated music loops are
included.

**Can I make clips from any video?** Only clip content you have the rights to use, and follow the platform's terms.

**I get "port 3000 is busy".** Run `./run.sh --stop`. If something else uses the port, start on different ones:
`./run.sh --port-web 3100 --port-worker 8797`.

**Where is my stuff?** In the `data/` folder next to `run.sh`: `data/projects` (downloads and transcripts),
`data/renders` (your exports). Deleting a project or export in the app removes its files.

**Something else is wrong.** See the Troubleshooting table in [README.md](README.md#troubleshooting).
