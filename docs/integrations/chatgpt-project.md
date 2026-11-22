# Add AbletonOps to the Ableton project

Status rechecked 1 November 2026: the app lists a **local Ableton** project rooted at `E:\Data\AbletonProjects` and a separate **cloud Ableton** project (`g-p-6ae7073d8fd4819181eb320f259ebd6a`). The cloud Chats view shows **No chats yet**; related accessible ChatGPT conversations currently appear outside it. This supersedes the earlier discovery result that no cloud Ableton project was returned. No repository attachment or chat move was performed. See the [chat review and access limits](../research/chat-review-2026-11-01.md).

## Attach the repository to the existing local project

1. In the desktop app, open **Projects**, then the **Ableton** project's menu.
2. Select **Edit project**.
3. Select **Add folder** and choose `E:\Data\GithubProjects\AbletonOps`.
4. Save/apply the change if the dialog offers that action. Start a new chat in Ableton and confirm that both folders are available.

Keep the current primary folder if music projects should remain the default. If future Git work should target AbletonOps by default, point to its folder in Edit project and choose **Make primary**.

[Official OpenAI project documentation](https://learn.chatgpt.com/docs/projects) describes multi-folder local projects and explains that Git operations use the primary repository. Adding a folder grants project chats file access; it is distinct from uploading a source snapshot or syncing an entire repository to the cloud.

## If you mean a separate ChatGPT cloud project

Open that project's **Sources** section and upload selected Markdown files, starting with README and the Move kit guide. Uploads are snapshots and must be refreshed after changes. Use a supported connected source if offered by your account. A Windows folder path alone does not connect a cloud project to the local repository. Nothing has been uploaded or pushed by this setup task.

## Working arrangement from the chats

Suggested division: keep durable notes and code in AbletonOps, discussions in the ChatGPT project, and Live/Move integration tests on the Windows PC. Cloud development is a possible future workflow, not a configured connection established by these chats. A clone, a GitHub remote, a project attachment and a cloud source are separate states; verify each explicitly. No upload, commit or push is implied by updating these notes.
