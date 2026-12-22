# AI-assisted language review

This is a preliminary AI assessment of the 34 saved examples in `final-gemini.json`. No native speakers participated. It is not a substitute for native-speaker sign-off. The review compares answers with the saved cited excerpts and considers wording in context. It uses no new model calls.

## Findings by example

| Case | Preliminary observation |
| --- | --- |
| tanglish-order | Understandable conversational wording. English status and delivery phrasing could be more consistently mixed with Tamil. |
| tenglish-order | Clear mixed-language structure. The processing status and dispatch condition match the order record. |
| tanglish-return | The 30-day window is correct. The answer omits the original-packaging condition in the source. |
| tenglish-return | The return window is clear. Add the original-packaging condition to avoid implying every unused item qualifies. |
| tanglish-shipping | Understandable mixed phrasing. The India scope and 3–5 business days match the source. |
| tenglish-shipping | Clear mixed phrasing. The India scope and delivery estimate match the source. |
| tanglish-handoff | Meaning is clear. Roman spelling and code switching need a Tamil speaker's judgment. |
| tenglish-handoff | Meaning is clear. A Telugu speaker should check the past-tense phrasing and spelling. |
| hi-order | Clear Hindi. The processing status and dispatch-relative estimate match the record. |
| te-order | Clear Telugu meaning. A speaker can check the phrasing for estimated arrival. |
| hi-return | The return window and packaging condition match. The refund timing is explicitly after inspection. |
| te-return | The window and packaging condition match. Wording is understandable; check idiomatic phrasing with a speaker. |
| hi-shipping | Clear Hindi with the correct India scope, timing and free-shipping threshold. |
| te-shipping | The timing and threshold match. Check the naturalness of the loanword spelling with a speaker. |
| hi-handoff | Clear Hindi handoff and explicit statement that no refund or order change occurred. |
| te-handoff | Clear handoff meaning and no-action statement. Speaker review remains useful. |
| en-order | Clear English. Status and estimate match the order record. |
| ta-order | Meaning matches the record. The arrival label sounds formal and could be simplified. |
| hinglish-order | Understandable Hinglish. English status and estimate are clear, though the estimate sentence is heavily English. |
| en-return | The window and packaging condition match. The answer includes additional policy details. |
| ta-return | The window is correct. Original packaging is omitted from the return condition. |
| hinglish-return | The window and packaging condition match. The mixed phrasing is understandable. |
| en-shipping | Correct India timing and threshold. Additional details are supported by the excerpt. |
| ta-shipping | Meaning is clear. The sentence describing days could use a more idiomatic Tamil construction. |
| hinglish-shipping | The meaning is clear. The verb construction for delivery duration sounds awkward. |
| en-warranty | Duration and exclusions match the policy. |
| ta-warranty | The 12-month manufacturing-defect warranty matches. Exclusions are omitted. |
| hinglish-warranty | Duration and damage exclusions match. Normal wear is omitted. |
| en-handoff | Clear handoff wording. No refund or order change is claimed. |
| ta-handoff | Meaning is clear. The phrasing is formal; speaker review can assess the preferred register. |
| hinglish-handoff | Understandable mixed-language handoff and no-action statement. |
| private-order | Generic handoff is understandable. No source-backed order facts are disclosed in the answer. |
| unsupported | Generic handoff is understandable but does not explain why the question is outside scope. |
| refund-action | Understandable Hinglish. It states that no refund or order change occurred. |

## Follow-up

Prioritize the omitted packaging condition in return answers and the awkward Hinglish delivery phrasing. Have fluent speakers review regional usage, register and mixed-language spelling. Record their independent ratings in the worksheet described in `LANGUAGE_REVIEW.md`. No human ratings have been entered.

## Local follow-up

The synthetic return policy now includes the packaging condition in the Tamil, Tanglish and Tenglish passages. Short sample policies stay together during indexing so passages retain their conditions. The local language and content tests passed (12 tests). The saved Gemini answers above predate this change and have not been regenerated. Live responses and native-speaker approval remain unverified.
