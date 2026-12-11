# ProHand Manus Teleoperation

This repository hosts the Manus glove teleoperation for ProHand hands. Powered
by Manus. There is one product line per branch. `main` carries no code: pick
the line that matches your hand and clone that branch.

![ProHand Gen2 Power following a Manus glove](assets/manus-prohand-teleop.gif)

| Product line | Branch | ProHand SDK | MANUS SDK | Status |
|---|---|---|---|---|
| ProHand Gen2 Power | `release/gen2` | 2.0.6.0 | 3.2.1 | current |

## Get a line

```bash
git clone --branch release/gen2 --single-branch https://github.com/Proception-AI/prohand-manus.git
```

Already cloned? `git fetch origin && git checkout release/gen2`.

## Releases

Every release is a tag named `<line>/<version>`:

```bash
git tag -l 'gen2/*'            # releases of the Gen2 Power line
git checkout gen2/2.0.0.0      # pin to one
```

Each branch has its own README, INDEX.md and CHANGELOG.md for that line. The
MANUS SDK is not in this repository. The README of each line tells how to get
it.

## Support

- Issues: https://github.com/Proception-AI/prohand-manus/issues
- Email: support@proception.ai
- Security, contributing and license: SECURITY.md, CONTRIBUTING.md and LICENSE on the branch of each line
