---
name: Bella&Bona Growth OS
description: Private city campaign dashboard
colors:
  forest: "#163d32"
  ink: "#172f26"
  muted: "#596961"
  page: "#f8f7f1"
  sky: "#e7f0dc"
  cream: "#fff7e2"
  edge: "#74887c"
  focus: "#bb4b2d"
  positive: "#269760"
  quiet: "#83958c"
  paper: "#ffffff"
  line: "#e0e5df"
  sage: "#e9f1e7"
  active: "#167350"
  tomato: "#bf432a"
typography:
  campaign:
    fontFamily: 'Manrope, "Segoe UI", sans-serif'
    fontSize: "clamp(2rem, 2.7vw, 2.8rem)"
    fontWeight: 800
    lineHeight: 1.23
    letterSpacing: "-.038em"
  title:
    fontFamily: 'Manrope, "Segoe UI", sans-serif'
    fontSize: "1.21rem"
    fontWeight: 800
    lineHeight: 1.23
    letterSpacing: "-.027em"
  count:
    fontFamily: 'Manrope, "Segoe UI", sans-serif'
    fontSize: "1.58rem"
    fontWeight: 750
    lineHeight: 1.17
  body:
    fontFamily: 'Manrope, "Segoe UI", sans-serif'
    fontSize: ".9rem"
    fontWeight: 500
    lineHeight: 1.5
  label:
    fontFamily: 'Manrope, "Segoe UI", sans-serif'
    fontSize: ".8125rem"
    fontWeight: 750
    lineHeight: 1.5
  caption:
    fontFamily: 'Manrope, "Segoe UI", sans-serif'
    fontSize: ".75rem"
    fontWeight: 500
    lineHeight: 1.5
rounded:
  radius: "15px"
  control: "9px"
  tag: "6px"
spacing:
  gap: "18px"
  pad: "24px"
components:
  button-primary:
    backgroundColor: "{colors.forest}"
    textColor: "{colors.paper}"
    rounded: "{rounded.control}"
    padding: "0 19px"
  button-secondary:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.forest}"
    rounded: "{rounded.control}"
    padding: "0 19px"
  button-plain:
    width: "36px"
    padding: "0"
  input:
    rounded: "{rounded.control}"
    padding: "12px"
  navigation:
    backgroundColor: "{colors.forest}"
    width: "238px"
  tag:
    rounded: "{rounded.tag}"
    padding: "4px 9px"
    textColor: "{colors.muted}"
  panel:
    rounded: "{rounded.radius}"
    padding: "{spacing.pad}"
    backgroundColor: "{colors.paper}"
  campaign:
    backgroundColor: "{colors.sky}"
    textColor: "{colors.forest}"
    rounded: "{rounded.radius}"
---
# Design System: Bella&Bona Growth OS

## Office Lunch Planner and CRM

The standalone planner reuses Manrope and the assessment bowl mark. A full-colour lunch bowl on checked cloth leads into the weekday table and a forest estimate with a peach action. At narrow widths a linked meal and cost summary precedes the controls. Amounts use tabular figures and local currency formats. Only the bowl enters on load and reduced motion skips that movement. The private CRM shares the dashboard rail and navigation. Filtered counts precede the inbox. The forest band groups office size, meal volume and employer cost. Sage highlights selected demand, the internal review action and contributing days. The timeline shows only recorded changes in Berlin time. On phones filters collapse and the short inbox links to details. The planner’s early result stays in normal flow to preserve keyboard visibility.

## Overview
**Creative North Star: "The city desk"**

This is an original assessment identity. The selected city anchors the dashboard. Its skyline sits along the edge of a pale campaign band, leaving room for the target and controls.

A dark navigation rail frames the ivory workspace. White panels group the evidence form, health checks and pipeline.

**Key Characteristics:**
- Layered city silhouettes
- Tabular counts
- Thin panel borders

## Colors
- **Primary** Forest ties navigation to the main action.
- **Secondary** Sage frames the synthetic sample label and the next step. Cream flags conflicts or uncertainty. Tomato highlights the target icon and unavailable services. Active green identifies inspected sources and available services.
- **Neutral** Ink carries values, muted green carries supporting text and pale lines divide white panels.

## Typography
Manrope uses tabular figures throughout. The campaign name and panel titles share a tight, heavy cut. Stage counts sit between them in size. Labels use a heavier weight than body copy and captions.

## Layout
The workspace spans 93.6% beside the rail, capped at 1376px. The lab and health panel share a 1.7 to 1 grid with a 310px minimum for health. The banner reserves a separate column for a 640 × 230 illustration. Below 1240px, panel padding drops to 18px and the rail narrows. At 900px the rail becomes a drawer. At 760px the scene moves below the controls, the panels stack and the four pipeline counts follow health in both visual and keyboard order. Phones use 17px panel padding and 14px gaps. Short laptops reduce spacing so the primary action stays visible.

## Elevation & Depth
**The Overlay Rule.** Only dialogs and temporary notices cast a shadow. The shared shadow is `0 14px 42px #112c2426`.

## Shapes
Panels and dialogs share broad corners. Controls use a smaller radius and tags the tightest. Simple line icons share a consistent stroke. The bowl and leaves on the van repeat the navigation mark.

## Components
- **Navigation** A lighter forest row marks the current page. Upcoming tools sit inside a collapsed disclosure. Escape returns focus from the drawer.
- **Buttons** Forest fills the main action. Outlined and plain buttons turn sage on hover. Pressing scales buttons to 97%. Busy buttons dim.
- **Fields** A fine border darkens on hover. Keyboard focus adds a 3px outline with a 3px offset. Errors appear below the affected controls.
- **Pipeline** Four zero counts separate source discovery, research, named buyers and qualification. Supporting metrics and definitions expand in place.
- **Evidence** A stronger field edge separates editable evidence from the white panel. The sample expands on small screens. Evidence links reveal individual statements. Technical details remain collapsed.
- **Status** Pair availability with text in the health panel. On narrow screens the header check or exclamation mark also conveys state without color.

## Illustration and motion

Each accepted city regenerates a local scene. Use fixed, trusted component identifiers in the SVG library and map canonical lowercase names in the JS registry. Districts divide bounded lots between roof shapes and windows. Keep the delivery vehicle and foreground palette consistent. Avoid claims of exact geography. To add a landmark, verify its identity first, draw the local group within the banner, register it and extend the visual and alias tests.

Button arrows move for 155ms. Changes in navigation, evidence and health use 210ms. The van eases into place over 430ms on a new scene. Motion never delays a request. Reduced motion disables animations and transitions. Loading only describes the outstanding request.
