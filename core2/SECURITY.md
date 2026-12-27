# Paiesta security

Report vulnerabilities to the repository owner through the project's GitHub security reporting channel or a private contact channel. Do not include credentials, user databases or sensitive documents in reports. Do not expose local services to untrusted networks. Only load trusted models and documents.

MCP path checks are defense-in-depth and are not an operating-system sandbox. Native OpenCode tools, process privileges, concurrent path substitution, Windows reparse-point behavior and sensitive contents inside permitted folders remain relevant security considerations. Paiesta's MCP file-policy checks restrict the three MCP modules they cover; they do not constrain every possible application access. Test with synthetic files and report reproducible issues.
