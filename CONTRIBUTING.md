# Contributing

You do not have to be a programmer. These help a lot:

- **"The game says something else."** You ran a sim in EU4 and a value is far from ours: open an issue with the MEIOU commit, the value and both numbers. This is the most useful report there is.
- **A knob is explained badly**, a word in the [wiki](wiki/Home.md) is strange, a picture is old. Say so, or change it: the wiki pages are the files in `wiki/`.
- **A historical source** that we missed: [realworld/README.md](realworld/README.md) says what a good observation looks like.

## Changing the code
[AGENTS.md](AGENTS.md) has everything: how to build and test, a recipe for each kind of change, and the short list of things not to touch. It is written for people and for AI agents.
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) shows how the parts fit together.

Before a pull request:
1. The tests of the part you changed pass, and new behaviour has a test.
2. `python tools/check_public.py` says *clean*. **No files of EU4 or MEIOU**, no names, paths or keys of your computer, also not in pictures.
3. If results of the engine change: say why, and validate against a committed sim ("Is it still right?" in AGENTS.md).
4. If something looks or works differently for users: change its wiki page in the same pull request.

Keep pull requests small, one topic each.

## Changing the wiki
Edit `wiki/*.md` here, not on GitHub's wiki page: that one is a copy and gets overwritten.
```sh
python tools/publish_wiki.py --check       # links, headings, pictures
python tools/publish_wiki.py --accuracy    # new numbers from docs/VALIDATION.md
python tools/doc_shots.py --help           # new pictures, always from the real engine
```
Write for somebody who balances numbers, does not program and reads English as a second language: short sentences, the task first, a new word explained once in the glossary. Try every claim.

Security problems: please do not open a public issue. Use *Report a vulnerability* on the Security page of the repository.
