# Feature Specification: Dark mode with a theme switch

**Feature Branch**: `claude/project-thread-6er0ri` | **Created**: 2026-11-27 | **Status**: Draft

**Input**: Kornel: "Implement dark mode for the web UI"

**Today**: the web view already has dark colours, but only when the operating system is set to dark. There is
no way to choose a theme in the app itself, and a few pieces (the password field, native audio controls) do not
follow the app's colours consistently.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Choose light, dark or system theme (Priority: P1)

Kornel opens the web view and uses a visible theme switch to pick light, dark, or "system" (follow the device).
The whole page changes immediately, and the choice is remembered the next time this browser opens QuickRead.

**Why this priority**: it is the request; today the theme cannot be chosen at all.

**Independent Test**: on the digest page, switch to dark, reload: the page is dark. Switch to light on a device
set to dark, reload: the page is light. Switch to system: the page follows the device again.

**Acceptance Scenarios**:

1. **Given** no saved choice, **When** the page opens, **Then** it follows the device setting (as today).
2. **Given** the switch, **When** Kornel picks dark (or light), **Then** every visible part of the page changes
   at once and the switch shows the current choice.
3. **Given** a saved choice, **When** the page is reloaded or reopened in the same browser, **Then** it opens in
   that theme with no flash of the other theme.
4. **Given** "system" is chosen, **When** the device switches between light and dark while the page is open,
   **Then** the page follows without a reload.

---

### User Story 2 - Every page reads well in both themes (Priority: P1)

Sign-in, digest (including the audio and podcast player), topics, chat, and the rating page opened from an email
link all look right and stay readable in both themes.

**Why this priority**: a theme switch that leaves parts of the app in the wrong colours is worse than none.

**Independent Test**: screenshots of each page in light and dark show no light-on-light or dark-on-dark text,
and form fields and the audio player match the chosen theme.

**Acceptance Scenarios**:

1. **Given** dark is chosen on a light device (or light on a dark device), **When** any page is shown, **Then**
   inputs, buttons and the audio player use the chosen theme's colours, not the device's.
2. **Given** the sign-in page or the rating page (no top bar), **When** it is shown, **Then** the theme switch is
   still available on that page.

### Edge Cases

- Browser storage blocked (private mode, disabled storage): the page still works and follows the device; the
  switch still changes the theme on the current screen (it is not remembered across a reload or sign-in).
- A saved value that is not one of light, dark or system: treated as system.
- Signing out does not reset the theme (it belongs to the browser, not the session).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Every page MUST offer a visible theme switch with three choices: light, dark, system.
- **FR-002**: The default (no saved choice) MUST be system.
- **FR-003**: The choice MUST be saved in this browser and applied before the page is first drawn on later visits.
- **FR-004**: With system chosen, the page MUST follow device theme changes while open.
- **FR-005**: All pages and controls (including the password field and native audio controls) MUST use the chosen
  theme's colours.
- **FR-006**: The switch MUST be usable by keyboard and announce its current choice to assistive technology.
- **FR-007**: The change MUST NOT weaken the page's existing security policy (no inline scripts allowed).

### Key Entities

- **Theme choice**: one of light, dark, system; stored per browser; never sent to the server.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Choosing a theme takes one or two clicks from any page, and the choice survives a reload 100% of
  the time when browser storage is available.
- **SC-002**: Reopening the app with a saved theme shows no visible flash of the other theme.
- **SC-003**: Body text meets WCAG AA contrast (4.5:1) against its background in both themes.
- **SC-004**: All five pages render correctly in both themes (verified by screenshots).

## Assumptions

- "Persisted" means per browser (local storage), not per account: single user, and no server change is needed.
- The existing dark colour palette (shadcn neutral) is kept; only how it is switched on changes.
- The switch is a single button that cycles light → dark → system, with an icon and a label naming the current
  choice; a menu would add a dependency for three options.
- The podcast player is the same native audio player as the audio digest, so covering one covers both.
