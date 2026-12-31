# Changelog

## Unreleased

- Says that a PDF is damaged, whether it is refused or repaired. A half-downloaded deck used to give blank slides without a warning.
- Says that a missing file was not found, and refuses to convert a file that is not a PowerPoint or Keynote file.
- Shortens very long names, turns long dashes in a source name into hyphens, and refuses an `--out` path that would write somewhere surprising.
- Never replaces an image in `preview`, and explains a folder that it cannot write to.
- Removes a handout that fails its own check.
- Says so when saving a layout replaces one with the same name, and does not name a handout after a saved layout whose options were changed.
- Gives the first run and conversions longer than the 2-minute default.
- Finds PowerPoint or Keynote in the home Applications folder too.
- Reads `show="false"` as a hidden slide too.
- Keeps error lines from the PDF library out of the JSON output.
- Quits PowerPoint after a conversion on Windows, unless it was already open. Not run on Windows yet.

## 0.1.0 - 2026-11-10

First release.

- Reads a PowerPoint or Keynote handout PDF, a deck saved one slide per page from PowerPoint, Keynote or Google Slides, or a PowerPoint or Keynote file converted to PDF.
- Finds every slide and its number with no typed-in positions, and stops with a plain sentence rather than guess when it cannot.
- Keeps each hidden slide's real number when given the original PowerPoint file.
- Builds a handout on A4 or US Letter, portrait or landscape, with 1, 2, 3, 4 or 6 slides per page.
- Notes beside, under, or beside and under each slide, as solid or dotted lines, a dot grid, blank space or a typeable box.
- Line and dot spacing from 4 to 12 mm, and smaller, medium, larger or exact slide widths.
- Places slides as vectors, so they stay sharp.
- Checks every handout before reporting it, and warns about photos that may print soft and slides under 70 mm wide.
- Saves named layouts and a usual layout on the person's own computer.
- A gallery of 11 numbered examples, each usable by name.
- Automatic conversion of PowerPoint and Keynote files, only when asked.
- An export guide for PowerPoint, Keynote and Google Slides.
