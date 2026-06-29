# Discord Setup

Discord is the notification rail. It is optional, but it makes Hermes visible.

## Create A Webhook

1. Open a Discord channel.
2. Channel settings -> Integrations -> Webhooks.
3. Create a webhook and copy its URL.
4. Put it in your Hermes env file:

```bash
echo 'DISCORD_WEBHOOK_URL=replace-me' >> ~/.hermes/.env
```

## Test

```bash
hermes-kit discord --root ~/.hermes test --message "Hermes operator kit is wired."
```

The command is safe. It sends one text message and does not mutate any external
system beyond the webhook post.

