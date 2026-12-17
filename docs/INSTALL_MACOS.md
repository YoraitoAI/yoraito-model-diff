# Install on macOS (Apple silicon)

The macOS build is a single executable inside a zip. It is unsigned and not notarized yet, so macOS shows a warning the first time. These steps are for a normal user.

1. Download `yoraito-model-diff-macos-arm64.zip` from the [v0.1.0-alpha.4 release](https://github.com/YoraitoAI/yoraito-model-diff/releases/tag/v0.1.0-alpha.4).
2. Check the download against `yoraito-model-diff-macos-arm64.zip.sha256` if you like:
   ```bash
   shasum -a 256 yoraito-model-diff-macos-arm64.zip
   ```
3. Double-click the zip to unzip it. You get a folder with `Yoraito Model Diff.command`, the app, and a short `README.txt`.
4. Double-click `Yoraito Model Diff.command`. If macOS says it cannot verify the developer, right-click the file, choose **Open**, then **Open** again.
5. A Terminal window opens and the app opens in your browser at `http://localhost:<port>`.
6. Choose two `.xlsx` or `.csv` files and click **Compare Models**. For Google Sheets, open **Google Sheets Comparison** and paste two public sheet URLs or IDs.
7. Keep the Terminal window open while you use the app. Close it to stop the app.

Your files stay on this computer. Nothing is uploaded. Review records and AI settings are stored in
`~/Library/Application Support/yoraito-model-diff`.

AI summaries are optional and off until you open **AI settings** in the sidebar and choose local Ollama or a cloud
provider with an API key. With Ollama, nothing leaves your computer.

This build is Apple silicon (arm64). On an Intel Mac, run from source or use the Claude Desktop extension.

For Claude Desktop, use the separate `claude-v0.1.0` release. It runs the MCP server locally; the standalone app is the browser-based UI described here.
