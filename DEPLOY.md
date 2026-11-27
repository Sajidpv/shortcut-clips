# Put Shortcut Clips online for free (use it from your phone)

This runs the app on a free Hugging Face Space, so your Mac is not needed.

1. Make a free account at https://huggingface.co/join.
2. Create a token: https://huggingface.co/settings/tokens > "Create new token" > type **Write**. Copy it.
3. In Terminal, in this folder, log in and paste the token when asked:
   ```
   .venv/bin/hf auth login
   ```
4. Deploy (replace `yourname` with your Hugging Face username):
   ```
   .venv/bin/python deploy/deploy_hf.py yourname/shortcut-clips
   ```
   Optional: add `--password "pick-a-password"` to set the app password in the same step. If a `.env` file has an
   `ANTHROPIC_API_KEY`, it is sent as a secret too (never printed).
5. Open https://huggingface.co/spaces/yourname/shortcut-clips > **Settings** > **Variables and secrets** and add
   these as **Secrets** (skip any already set by step 4):
   - `APP_PASSWORD`: the password that protects your app. The Space URL is public, so do not skip this.
   - `ANTHROPIC_API_KEY`: your Claude API key (or paste keys later in the app under Settings).
6. Wait for the build (about 5-10 minutes the first time; the Space page shows "Building" then "Running").
7. Open `https://yourname-shortcut-clips.hf.space` on your phone. Enter your `APP_PASSWORD` on the sign-in page (it remembers you for 90 days).
   Then use the browser's Share > **Add to Home Screen**.

## Good to know

- A free Space goes to sleep after about 48 hours of no use. Opening the link wakes it up (takes a minute).
- The disk is wiped whenever the Space restarts or sleeps. **Download your exports** when you finish a clip.
- Free CPU is slower than your Mac: transcription uses the "base" model by default (set `SC_WHISPER_MODEL` as a
  Variable to `tiny` or `small` to change it). Long videos take a while.
- Ollama and Apple GPU features are not available online; use Claude/OpenAI/Gemini or the built-in rules.

## If YouTube says "Sign in to confirm you're not a bot"

YouTube often blocks cloud servers. Fix it by giving the app a login cookie:

1. Make a throwaway Google account (do not use your main one; it can get flagged).
2. In Chrome or Firefox, sign in to YouTube with it, then install a "cookies.txt" extension
   (for example "Get cookies.txt LOCALLY").
3. On youtube.com, click the extension and export cookies in **Netscape** format. Open the file and copy everything.
4. In Space Settings add a **Secret** named `YTDLP_COOKIES` and paste the whole file contents. Restart the Space.

Optional: a `YTDLP_PROXY` secret (for example `http://user:pass@host:port`) routes downloads through a proxy.
