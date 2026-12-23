# Frontend update notes

## Changes in this update
- Kept the original Archie robot as the Home hero mascot.
- The Home hero now uses a compact layout while the source picker is closed, reducing the unused vertical space.
- The Analyze project button toggles the three source choices open/closed; the choices appear only after opening it.
- Clicking Analyze or submitting any source while signed out redirects to `/login?next=/#analyze`.
- Removed the recently analyzed projects strip from the Home page.
- Reused the Home Archie illustration in the live analysis progress panel.
- Fixed the Overview and Architecture grids so short panels no longer stretch to the height of neighboring panels.
- Removed obsolete CSS selectors and unused/overwritten hero and analysis images that had no remaining references.

## Validation
- Frontend tests: `npm test` — 8/8 passed.
- TS/TSX/JS/JSX syntax transpilation check: 67 files checked, no syntax errors.
- A full Next.js production build was not completed in the sandbox because dependency installation (`npm ci`) timed out. Run `npm ci`, `npm run build`, and `npm test` in `frontend` on the target machine before deployment.
