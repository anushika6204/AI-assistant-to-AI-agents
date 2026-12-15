# Publish to GitHub (public) - the assessment requires a public repo

```bash
cd agentic-ai-topic1                       # the .git history (one commit per task) is already here
gh repo create agentic-ai-topic1 --public --source=. --remote=origin --push
# no gh CLI?  create an empty PUBLIC repo on github.com, then:
# git remote add origin https://github.com/<you>/agentic-ai-topic1.git && git push -u origin main
```
Before pushing: `./scripts/check_secrets.sh` must print "no hard-coded keys found", and regenerate evidence with a real
model (`LLM_BACKEND=openai ./scripts/run_all.sh`). Check the repo URL opens in a private/incognito window.
Then record the video (docs/DEMO_SCRIPT.md), paste both links + a summary into the LMS Description field.
