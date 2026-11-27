# Mod menu style

The floating menu attaches to the current Activity’s decor view. Its translucent panel
(`#E00E0E14`) has 16 dp corners, lavender accents (`#B89AFF`, `#6B5BFF`), and flat dark
buttons (`#1A1A24` with a `#3A3550` border).

- Tap the bubble to open or close the menu. Drag the bubble or the panel header to move it.
  Both stay inside the usable window as its size or orientation changes.
- Scroll through the controls, or drag the scrollbar on long lists. The panel uses two columns
  when both fit at the current text size. The close button stays in the header while you scroll.
- Tap a toggle to switch it. For numeric controls, drag the slider, use the step buttons, or
  tap the value label to enter an exact number.
- **X** closes the panel. **Hide** also hides the bubble. Tap its last position to reopen the
  panel at the same place in the list.

`MENU_BUBBLE_TEXT`, `MENU_TITLE`, and `MENU_SUBTITLE` set the menu labels. Register features
in display order with their labels, defaults, and numeric ranges. The menu reads these
definitions when it opens. [Template configuration](../app/src/main/java/com/template/lsposed/TemplateConfig.java) · [Feature registry](../app/src/main/java/com/template/lsposed/FeatureRegistry.java)
