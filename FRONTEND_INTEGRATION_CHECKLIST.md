# HarmLock Frontend Integration Checklist

Purpose: Track pending frontend integrations so that no functionality is forgotten during future development.

> **Guidelines**
> - Preserve the existing HarmLock UI design.
> - Mark tasks complete (`[x]`) only after implementation and verification.
> - Do not present Demo Mode or mock results as real live results.

## F3 — Search & Detect
- [ ] Connect person, channel and keyword search inputs to the live backend.
- [ ] Connect date filters and daily search.
- [ ] Connect relevance and latest-video (date) sorting controls.
- [ ] Display input validation errors.
- [ ] Implement channel candidate selection and confirmation, including single-candidate confirmation.
- [ ] Display real YouTube video results.
- [ ] Display Strong, Weak and Uncertain metadata relevance indicators.
- [ ] Display fetched comment count separately from total video comment count.
- [ ] Display actual harmful comment count after ML integration.
- [ ] Display severity classification.
- [ ] Display loading indicators.
- [ ] Handle empty search results.
- [ ] Display partial and incomplete comment retrieval warnings.
- [ ] Display quota exhaustion and temporary rate-limit messages.
- [ ] Display network and API errors.
- [ ] Connect Collect Evidence functionality in coordination with Meharin.
- [ ] Connect Save & Monitor functionality.
- [ ] Clearly distinguish Demo Mode from Live Mode.

## F5 — Personalized Alerts
- [ ] Connect monitoring preferences.
- [ ] Display saved monitoring targets.
- [ ] Connect automatic monitoring results.
- [ ] Display real harmful-comment alerts.
- [ ] Prevent duplicate alerts.
- [ ] Connect notification history and read/unread status.
- [ ] Connect monitoring management controls.

## Final Verification
- [ ] Verify multilingual text rendering.
- [ ] Verify emojis and masked words.
- [ ] Verify loading, success, empty, partial and error states.
- [ ] Verify backend and ML integration.
- [ ] Verify that no mock results are presented as real results.
- [ ] Complete end-to-end testing.
