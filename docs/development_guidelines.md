# Development Guidelines

## Folder ownership
Each member exclusively edits files inside their assigned `modules/member_N_.../` directory during independent development.

## No cross-module dependencies
- Do not import another member's module.
- Do not edit another member's files.
- Use local sample data and mock adapters.
- Each module must have a documented standalone run command.

## Inside each feature folder
Recommended contents:
- `src/` – implementation.
- `sample_data/` – fixtures and mock responses where useful.
- `README.md` – feature purpose, inputs, outputs, setup, run instructions, limitations.
- Tests may live in the member-level `tests/` folder.

## Git workflow
1. Work on your assigned branch.
2. Pull the latest changes before starting a session.
3. Commit only your assigned module files.
4. Push your branch.
5. Open a Pull Request to `main`.
6. Do not merge changes to shared contracts without team agreement.

## Secrets and data
- Never commit `.env`, API keys, passwords, tokens or personal data.
- Use `.env.example` for variable names and placeholders.
- Respect provider terms, rate limits, privacy and licensing.

## Integration phase
The designated integration owner controls `integration/`. Other members may review, test and suggest fixes. Any fix to a member-owned module should be made by that module's owner or explicitly coordinated with them.
