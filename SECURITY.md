# Security Policy

## Reporting Security Vulnerabilities

Proception Inc. takes the security of its software and hardware seriously. If you find a security vulnerability,
report it responsibly.

### How to Report

**DO NOT** open a public GitHub issue for a security vulnerability.

Report it to:

- **Email**: support@proception.ai
- **Subject**: [Security] Short description of the issue

### What to Include

- Type of vulnerability
- Affected package version(s)
- Platform and hand model
- Steps to reproduce the issue
- Possible impact
- Proof of concept (if you have one)
- Suggested fix (if you have one)

### Response Timeline

- **Acknowledgment**: Within 48 hours
- **Initial Assessment**: Within 5 business days
- **Status Updates**: Every 7 days until resolved
- **Fix Release**: Depends on the severity (critical issues first)

### Disclosure Policy

- We work with you to understand and correct the issue.
- Do not disclose the issue publicly until we release a fix.
- We credit you in the security advisory, unless you want to stay anonymous.

### Scope

**In Scope:**

- The `proception-hand-manus` Python package and its commands
- The glove bridge (`manus-bridge`)
- `install.sh`
- Input validation of glove data, mapping profiles and command-line options

**Out of Scope:**

- Physical attacks on hardware
- Issues in third-party components: the MANUS SDK, Manus Core (report them to their maintainers)
- Issues in the ProHand SDK and its driver (report them through the ProHand SDK repository)
- Social engineering attacks

### Security Best Practices

1. **Keep the package up to date.** Use the latest release of your product line.
1. **Network security.** With Manus Core in `remote` mode, keep Manus Core and this PC on a trusted network. Do not
   expose driver TCP ports to untrusted networks.
1. **Access control.** Limit physical and software access to the hands and the gloves.
1. **Safety.** Keep people and objects clear of a hand while it can move.

### Contact

- **General Support**: support@proception.ai
- **Sales Team**: sales@proception.ai
- **Website**: https://proception.ai

______________________________________________________________________

**Proception Inc.**
Updated: 2026-12-08
