# Dashboard responsive layout — build 0.1.1

The dashboard now uses a dedicated responsive stylesheet layered after the existing visual system. The control-room label is updated to Nexora. The API and trading/research logic are unchanged.

## Layout behaviour

- Desktop (>1120px): keeps the two-column app shell and full sidebar.
- Compact desktop/tablet (1120px and below): narrows the sidebar, reduces content padding and changes KPI cards to two columns.
- Tablet/small laptop (820px and below): switches to a single-column shell, moves navigation into a horizontally scrollable row, removes the sticky full-height sidebar, and stacks the major content grids.
- Mobile (560px and below): uses one-column KPI/form/event layouts, stacks the hero and action buttons, tightens spacing, and keeps wide data tables horizontally scrollable rather than crushing their columns.

## Width and overflow safeguards

- Grid children and main content use `min-width: 0` to allow shrinking.
- Long descriptions and identifiers can wrap instead of forcing the page wider.
- Inputs can shrink to the available container width.
- Data tables retain a readable minimum width inside their own horizontal scroll container.
- The sidebar navigation can be scrolled horizontally on narrow screens.

## Files

- `apps/dashboard/src/main.tsx` imports the responsive layer after `styles.css`.
- `apps/dashboard/src/responsive.css` contains the breakpoint and overflow rules.

No backend endpoints, database tables, strategy logic, risk rules, paper orders or live execution permissions were changed. The CSS has been statically reviewed; the Vite production build and visual browser check still need to be run on the user's Windows project after applying this patch.
