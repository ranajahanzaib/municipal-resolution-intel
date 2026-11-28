# Data dictionary

| Field                                    | Meaning                                                                                                                                 |
| ---------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| `unique_key`                             | NYC source identifier                                                                                                                   |
| `created_date`, `closed_date`            | Source request timestamps; closure is not proof of resolution                                                                           |
| `agency`, `agency_name`                  | Source responding agency                                                                                                                |
| `complaint_type`, `descriptor`, `status` | Source classification/status                                                                                                            |
| `resolution_description`                 | Original source text; restricted to local bronze                                                                                        |
| `redacted_text`                          | Source description after pattern-based personal-data redaction                                                                          |
| `normalized_text`                        | Case-folded, whitespace/punctuation normalized redacted text                                                                            |
| `template_text`                          | Current exact-match normalization, same representation as normalized text                                                               |
| `redaction_count`                        | Number of substitutions performed, not a measure of redaction completeness                                                              |
| `boilerplate_score`                      | Exploratory heuristic based on exact normalized reuse and generic phrase cues                                                           |
| `information_score`                      | Mean of nine binary cues about reported actions, conditions, outcomes, context, and limitations; text length alone does not increase it |
| `exact_template_count`                   | Number of identical normalized descriptions in the processed snapshot                                                                   |
| `information_components`                 | Binary cue groups contributing to the separate information heuristic                                                                    |
| `boilerplate_components`                 | Exact normalized reuse and generic phrase components                                                                                    |
| `taxonomy_labels`                        | Rule matches with textual evidence and uncalibrated strengths                                                                           |
| `embedding_text`                         | Redacted normalized text supplied to the configured embedding model                                                                     |

The original `resolution_description` is retained only in local bronze data and is not part of the silver schema. Redaction is pattern-based and may miss personal information.
