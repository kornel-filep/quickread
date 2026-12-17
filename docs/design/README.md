# QuickRead reader design

Use the web digest for the full reading experience. Use the morning briefing for a quick scan.
Design for the iPhone first. Use the available width on a MacBook.

## Approved references

These mockups show the design target. They use sample stories and controls.
Follow the rules below if a mockup omits a detail. See the [glossary](../../GLOSSARY.md) for terms.

| Reference | What to check |
| --- | --- |
| [Phone in dark mode](phone-dark.png) | Header height, topic row, lead photo and headline |
| [Desktop in dark mode](desktop-dark.png) | Outer margins, split lead story and story grid |
| [Phone in light mode](phone-light.png) | Contrast and the same visual order |
| [Short digest without photos](short-digest.png) | Headline size and audio player during playback |
| [Morning briefing](briefing.png) | Email length, links and spacing |

## Shared visual rules

Use the [theme variables](../../web/src/index.css) and [existing controls](../../web/src/components/ui/).
Keep the same type, colours and navigation on Digest, Topics and Chat. The QA dashboard is separate.

| Element | Rule |
| --- | --- |
| Page | Use `background` and `foreground`. Use near-black in dark mode and white in light mode. |
| Type | Use a sans-serif font. Give the lead headline the most weight. Use smaller bold titles for other stories. Use regular text for summaries. |
| Details | Use `muted-foreground` for the date, source, topic and reading time. Keep these details legible. |
| Sections | Align text and pictures to the same edges. Use space and thin `border` lines between stories. Avoid a separate box or shadow around each story. |
| Controls | Use monochrome icons with accessible names. Underline the active tab. Show keyboard focus with `ring`. |
| Photos | Keep the original colours. Keep text outside the photo. If a photo fails to load, remove its space. |

Use dark mode on the first visit. Respect saved light, dark and system choices.
Keep the [initial theme](../../web/public/theme.js) and the [theme switch](../../web/src/lib/theme.ts) in sync.
Keep the QuickRead name simple. Omit newspaper decoration and AWS branding.

## Account and first visit

- Detect the first supported browser language. Use English if none matches. Offer English and Hungarian on the sign-in screen.
  Keep the interface, source selection and written digest language independent. Show original publisher names and links.
- Use a single column and a compact QuickRead header. Give each step one clear heading and one primary action.
  Keep the first name, password and email labels visible. Allow autofill and paste.
- Greet the reader by name. Show progress through topics, recent coverage, optional reactions and review.
  Use short fades and small movements. Remove movement when the reader requests reduced motion.
  Move focus to the new heading. Preserve keyboard focus on a repeated action.
- Use real headlines. Show their source. Offer a way to skip the exercise or stop early.
  Make selected, retained and excluded topics clear. Allow review before changes take effect.
- Show a separate switch for daily email, English podcasts and product improvement. Explain use of the data.
  Start email on and the other two switches off. Show preparation, retry and empty states.
- Test long Hungarian labels, large text, narrow touch screens, both themes and keyboard use.
  Sign out in another tab. Verify that private content disappears.

## Web digest

1. Keep the top bar compact. On phones, show QuickRead, the theme switch and a menu.
   Include Topics, Chat, earlier digests, Settings and sign-out. Show administration only to the administrator. Show these controls directly on desktop.
2. Show the date, story count and reading time. Use the reader’s first name and the time of day on the device.
   For an earlier digest, use the publication date in place of the greeting.
   Show the introduction when available.
3. Keep the audio control near the top. During playback, keep a small player visible when the reader scrolls.
   Keep the last story and its controls clear of the player. Show audio only when a recording exists. Keep earlier recordings available.
4. Start with **All** selected. Show only topics in this digest. Let the topic row scroll horizontally on phones.
5. Give the first story the lead position. If its photo is missing, give the headline more space.
   Keep the same story first. Do not add a substitute picture.
6. Show the source, topic when available, linked headline and full summary.
   Put the reason under **Why this matters**. Let the reader expand it.

On phones, use one column. Put the lead photo above its headline. Use small thumbnails beside secondary titles.
Let long summaries use the full row. Keep the lead visible on the first screen.

On desktop, align the header and digest with small outer margins. Put the lead photo beside the lead text.
Use two columns for other stories. Use three when each column has room for a readable summary.
Keep the story order from left to right, then top to bottom. Avoid a narrow page with wide empty margins.

When the reader selects a topic, show the matching stories in compact form.
Update the count and estimate reading time from the visible summaries. Audio still covers the full digest.
Select **All** to restore the lead and the full list.

Keep the original story order and feedback links. A filter must preserve each story's original index for feedback.
The separate feedback feature defines its controls. This design does not change ranking or add story tracking.

## Morning briefing

Use one column, bold headlines and thin lines. Omit pictures.
Show the date, short introduction, **Open QuickRead** button and audio link when available.
Include the lead headline and summary. For each other story, show the headline and source.
Use the written digest language. Keep article links and signed feedback links.
Include an unsubscribe link. Verify the signed-in reader before a rating or unsubscribe action.
Keep the same content in plain text.

## Check a change

- Compare the affected views with the references above. Check both themes and a saved system preference.
- Try a long headline, a missing photo and a short digest. Check that the page fits the screen at larger text sizes.
- Use the keyboard and touch controls. Check focus, topic selection and playback while scrolling.
- Check that a filtered rating still applies to the correct story. Check the original order after you select **All**.
- For email changes, check light and dark backgrounds, the plain text version and the destination of each link.
