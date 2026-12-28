# Repository metadata

[Create a fine-grained PAT](https://github.com/settings/personal-access-tokens/new)
named TuneCurrent AI Software Factory for 90 days. Select TuneCurrent and only
tunecurrent-ai-music-feedback. Request Metadata, Contents, Issues and Pull
requests read-only with all other permissions disabled. Obtain organization
approval. In owner-only .factory/github.env configure FACTORY_GITHUB_ keys
TOKEN, API_URL (https://api.github.com), OWNER, REPOSITORY and independent
random WEBHOOK_SECRET (at least 32 characters). Run make github-check.
On compromise revoke immediately in GitHub. Stop consumers, atomically replace
the 0600 file preserving the webhook key, recheck identity, restart and retire
the previous token. Track expiry manually. Never use the PAT for git push.
