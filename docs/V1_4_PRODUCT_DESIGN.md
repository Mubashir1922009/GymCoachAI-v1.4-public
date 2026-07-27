# GymCoachAI v1.4.0 product design principles

## Product promise

GymCoachAI helps a person understand a training decision, see the evidence
boundary, and choose a sensible next step. The public release target is a
no-account scholarship demo, not a fake commercial platform.

## Ethical behavior

1. **Five-second clarity:** each screen has one obvious primary action.
2. **Truth before polish:** samples are labelled and empty personal data stays
   empty.
3. **User-chosen personalization:** adapt only to preferences the user supplies;
   never claim personality or medical inference.
4. **Evidence near claims:** show matching registered metadata, not invented
   citations or hidden raw passages.
5. **Recovery is valid:** rest or reduced training is not framed as failure.
6. **No dark patterns:** no shame, streak pressure, fear, guarantees, or fake
   urgency.
7. **Accessible defaults:** readable contrast, keyboard focus, semantic labels,
   large targets, responsive layouts, and reduced-motion support.
8. **Clear limits:** provider/index degradation, educational status, and missing
   features are visible rather than concealed.

## Stage 4 web journey

1. Landing page explains value, evidence, privacy, and limitations.
2. Onboarding saves explicit coaching preferences in the browser.
3. Dashboard identifies whether a browser profile is loaded.
4. Sample workout/readiness cards remain visibly illustrative.
5. Ask GymCoachAI sends the displayed sample workout and bounded recent context.
6. Evidence-backed replies show cited source metadata.
7. Privacy, terms, profile deletion, and conversation clearing are reachable.

## Acceptance principles

A public page is not complete unless it:

- works at 360 px and desktop widths;
- exposes a clear primary action and keyboard focus;
- handles loading, empty, degraded, timeout, and error states;
- never presents sample metrics as personal history;
- never exposes provider keys, raw exceptions, raw retrieved passages, or
  unsanitized AI HTML;
- distinguishes local Streamlit persistence from stateless public web behavior;
- states that the product is educational and not medical care.
