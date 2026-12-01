# Ollama GHR PR
<i>>Ollama GHR PR

To set up a self-hosted GitHub Actions (GHA) runner with Ollama to automatically review Pull Requests (PRs), you will install the runner and Ollama on your local machine or server, then configure a workflow that triggers on pull_request events.

1. Set Up the Self-Hosted Runner & Ollama
    - Install Ollama & Pull a Model: Install Ollama on your host machine and pull a coding-focused model (such as qwen2.5-coder or llama3.2):
    ```bash
    curl -fsSL https://ollama.com | sh
    ollama pull qwen2.5-coder:7b
    ```
    (Ensure the Ollama service is running locally on http://localhost:11434.)
    - Register the GitHub Actions Runner: Go to your GitHub repository: Settings > Actions > Runners > New self-hosted runner.
        - Select your OS and architecture, then run the provided download and ./config.sh commands on your machine.
        - Give the runner a custom label (e.g., ollama-runner) during configuration so you can target it specifically.
        - Install and start it as a background service (on Linux/macOS):
        ```bash
        sudo ./svc.sh install
        sudo ./svc.sh start
        ```

2. Create the PR Review Workflow
    - Create .github/workflows/ollama-pr-review.yml in your repository. This workflow grabs the PR diff, sends it to your local Ollama instance, and posts the review as a PR comment.
    ```bash
    name: Ollama AI PR Review

    on:
    pull_request:
        types: [opened, synchronize]

    permissions:
    contents: read
    pull-requests: write

    jobs:
    ai-review:
        # Target your self-hosted runner
        runs-on: [self-hosted, ollama-runner]
        steps:
        - name: Checkout code
            uses: actions/checkout@v4
            with:
            fetch-depth: 0

        - name: Get PR Diff
            id: diff
            run: |
            git diff origin/${{ github.base_ref }}...HEAD > pr.diff

        - name: Run Ollama Review
            env:
            GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
            PR_NUMBER: ${{ github.event.pull_request.number }}
            run: |
            # Construct JSON payload safely using jq
            PROMPT="Review the following git diff for bugs, security issues, and improvements. Be concise:\n\n$(cat pr.diff)"
            
            PAYLOAD=$(jq -n --arg model "qwen2.5-coder:7b" --arg prompt "$PROMPT" \
                '{model: $model, prompt: $prompt, stream: false}')

            # Query local Ollama API
            RESPONSE=$(curl -s http://localhost:11434/api/generate -d "$PAYLOAD" | jq -r '.response')

            # Post result to the PR using GitHub CLI
            gh pr comment "$PR_NUMBER" --body "### 🤖 Local Ollama Code Review\n\n$RESPONSE"

    ```
3. Security & Practical Considerations
    - Private Repositories Only: GitHub strongly warns against using persistent self-hosted runners on public repositories, as any user can open a PR and execute arbitrary code on your host machine
    - Context Window Limits: Large PR diffs can exceed a local model's default context length (num_ctx). Consider filtering git diff to specific file extensions (e.g., -- '*.py' '*.ts') or passing "options": {"num_ctx": 8192} in the Ollama API payload.
    - Required CLI Tools: Make sure jq and the GitHub CLI (gh) are installed on your runner machine, or use actions/github-script to post the comment instead