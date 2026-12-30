# fanmail

An [Agent Skill](https://agentskills.io) that turns a type of role, and optionally a startup's name, into ready-to-send outreach emails.

    /fanmail Acme agent engineering
    /fanmail agent engineering          # any startup
    /fanmail agent engineering, recently funded
    sent on linkedin
    Ada replied

- **Research.** Two subagents read what people at the company have published and find out who does the work you want to do.
- **Memory.** Research is saved per company and reused: the next run starts with people you haven't contacted, checks that they are still a fit, and refreshes the file afterwards. It asks for your schools and groups once.
- **Recently funded startups, if you ask.** Finds companies with a big, recent round and an open role like yours, then picks one and carries on as usual. The size, age, headcount and locations are in your config, and anything you say overrides them for one run. The emails never mention the money.
- **Two emails to a person.** A 7-Point Email (*The 2-Hour Job Search*, under 75 words) and a longer one that ties their work to yours (*Beyond Cracking the Coding Interview*, up to 120 words). If there is no suitable person, one email to the company inbox.
- **Only true claims.** Everything it says about you traces to files you list. It checks the piece it refers to before writing.
- **Drafts only.** You get the emails in the chat, ready to copy. It looks for a public address and says whether it is published or a guess. You press send.
- **Follow-ups.** Say "sent" and it adds to-dos to your daily notes 3 and 7 business days later (weekends skipped, holidays not).

## Install

```sh
npx skills add ida314/skills --skill fanmail
```

Needs Python 3.11+. Your details live in `~/.config/fanmail/config.toml` ([template](templates/config.toml)). Its own files, all Markdown, live in `~/.local/share/fanmail/`. To read them in a notes app such as Obsidian, symlink that folder into it.
