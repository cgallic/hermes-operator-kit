# Viewer Guide

This repo is for someone who already has Hermes running and wants the operating
layer Connor uses around it.

You are not installing a chatbot. You are adding four habits to an existing
Hermes box:

1. **Memory**: everything important becomes a Brain event.
2. **Skills**: repeatable operator workflows live in `SKILL.md` files.
3. **Loops**: daily reports, learning reports, research capture, and paperboy
   digests run on a schedule.
4. **Approvals**: public actions become queued proposals before execution.

## What To Look For

After setup, run:

```bash
hermes-kit doctor --root ~/.hermes
hermes-kit brain --root ~/.hermes list
hermes-kit skills --root ~/.hermes list
hermes-kit learn --root ~/.hermes
hermes-kit paperboy --root ~/.hermes digest
```

The important output is not one report. It is the loop:

```text
source -> Brain event -> skill prompt -> proposed action -> operator decision -> learning report -> better skill
```

That loop is what brings a plain Hermes install closer to Connor's setup.

