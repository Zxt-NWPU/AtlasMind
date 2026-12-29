# ACTION_SEND successful device run

MuMu Player 6.8.23.0 / Android 15 SDK 35. Random public test shell, synthetic account, temporary database and script model.

1. Start the synthetic Reader and invoke Android ACTION_SEND through the actual system chooser.
2. Choose the temporary AtlasMind shell and the synthetic coach.
3. Confirm text is appended exactly once: 23 Unicode characters including quotation marks and a newline.
4. Compare the prior unsent draft and attachment count before/after. Draft remains; count is 0 before and after.
5. Check server event counter: /turn delta 0.
6. Repeat and cancel the app import sheet. Return to the same coach with the draft unchanged and /turn delta 0.

Result: pass for this ACTION_SEND path and cancellation. Existing non-empty attachment preservation, account switching, file-picker import and OPPO/ColorOS remain unverified.

Evidence: send-accepted-to-unsent-draft.png. Detailed consolidated matrix: results.md.
