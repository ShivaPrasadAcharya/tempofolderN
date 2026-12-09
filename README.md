# tempofolderN

Extract the ZIP into the root of the template repository and commit all files to main, including .github/workflows/pages.yml and the hidden .gitkeep markers. Enable **Template repository** in the repository settings. Use **Use this template → Create a new repository** for each numbered copy.

In each new repository, choose **Settings → Pages → Source → GitHub Actions**, then run the **Publish folder catalogue** workflow from Actions. Subsequent pushes to main rebuild the site. The deployed site uses its own repository name and links.

Folder/A through Folder/Z start empty. The hidden markers preserve the folders in Git. Select a folder to browse it. Use Add files to upload, and Edit Files to open a folder or edit its display name in Rename.json. Other folder names are supported. Open Copy repository link to copy the repository or folder URL.

Click the clock to open the catalogue. For a local preview, run python scripts/build-index.py and open index.html. GitHub actions in the toolbar are available on the deployed site.
