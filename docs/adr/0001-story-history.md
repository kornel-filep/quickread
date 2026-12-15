# Keep story history in DynamoDB

A correction can have the same URL and almost the same text as the original report.
Use Titan and S3 Vectors to find related coverage. Similarity alone cannot establish that an article is a repeat.
Keep story identities, dated entries, source excerpts and follows in DynamoDB so that later edits to a source or changes to search results do not replace the record of previous coverage.
