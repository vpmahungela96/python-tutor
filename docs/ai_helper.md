# The AI helper (optional)

Python Tutor works completely offline. The AI helper is an extra that you
can turn on if you want more help than the built-in hints and error tips.

It is **off by default**. While it is off, the app never connects to the internet.

## What it does

- In a lesson, open the **🤖 Ask AI** tab (or click **🤖 Ask AI** in the toolbar).
- In the Playground, click **🤖 Ask AI** at the top right to show the side panel.
- Use the quick buttons **Explain my error**, **Give me a hint** or
  **Review my code**, or type your own question.

The AI sees your current code, the latest output and error messages, and
(in lessons) the exercise. **It is never sent the lesson's solution**, and in
lessons it is told to give hints, not answers. Each lesson starts a new conversation.

AI answers can be wrong. Treat them like advice from a classmate, and check them by running your code.

## Turning it on

Open **File → Settings… → AI helper**, tick **Turn on the AI helper**, then
choose a provider.

| Provider | Cost | Internet? | Key? |
|---|---|---|---|
| **Ollama** | Free | No: runs on your computer | No |
| **Google Gemini** | Free tier | Yes | Yes (free) |
| **Groq** | Free tier | Yes | Yes (free) |
| **OpenRouter** | Some free models (names end in `:free`) | Yes | Yes |
| **Other** | Depends | Depends | Depends |

After choosing a provider: paste the key if it needs one, click **Load models**,
pick a model, then click **Test the connection**.

Free plans have limits (for example, a number of requests per minute or per
day). If you see "Too many requests", wait a little and try again.

### Ollama (private and offline)

1. Install Ollama from https://ollama.com.
2. Open a terminal (Command Prompt) and download a model, for example:
   ```
   ollama pull llama3.2
   ```
   Smaller models are faster on ordinary computers; bigger ones give better answers.
3. In Settings choose **Ollama**, click **Load models**, and pick the model.

### Online providers

Get a free key from the provider's website (Settings shows a **Get a key**
link), paste it into **API key**, then **Load models**.

When an online provider is used, your questions, code and program output are
sent to that company. Don't type personal information into your programs or questions.

## Where the key is stored

Keys are saved only on your computer, in
`%APPDATA%\PythonTutor\settings.json`, and are sent only to the provider
you chose. Anyone who uses your Windows account can read that file, so on a
shared computer use Ollama or remove your key when you're done.
