# QuickRead

QuickRead gives each reader a daily selection of news.

## Language

**Reader**:
A person with a QuickRead account and personal news preferences.
_Avoid_: User

**Administrator**:
The only **Reader** who can manage invitations and accounts. This role gives no access to the private content of other **Readers**.
_Avoid_: Superuser

**Invite code**:
A single-use code from the **Administrator** that lets a person create a **Reader** account with an email address of their choice. The person uses the code when they verify the address.

**Disabled account**:
A **Reader** account that the **Administrator** has suspended. QuickRead keeps the reader's data and stops sign-in and digest generation until the administrator restores access.

**Taste calibration**:
The process that helps a **Reader** set or refine news preferences. The **Reader** can select interests, exclude subjects and rate sample headlines.

**Product improvement**:
The optional use of responses from **Taste calibration**, **Ratings** and **Blind comparisons** to evaluate QuickRead for all **Readers**. Each **Reader** can withdraw permission without affecting their own **Learned preferences**.

**Digest**:
The ordered selection of stories for one **Reader** for one day. The web version stays available when the **Reader** turns off the **Morning briefing**.
_Avoid_: Newspaper, edition

**Lead story**:
The first story in a **Digest**. It has the most prominent position, even when it has no picture.
_Avoid_: First article with a picture

**Morning briefing**:
The optional short email version of the **Digest**. It includes the summary of the **Lead story** and the headlines of the other stories.
_Avoid_: Full email digest

**Podcast**:
An optional English audio episode about selected stories in a **Digest**. An English reading of the digest can replace the episode if the deep dive is unavailable.

**Source languages**:
The languages of the original articles that a **Reader** wants QuickRead to consider.

**Digest language**:
The language of the written **Digest** and **Morning briefing**. It can differ from the **Source languages** and the language of the app.

**Reading time**:
The estimated time to read the story summaries in a **Digest**. It excludes the original articles and audio.
_Avoid_: Article reading time

**Topic**:
An area of interest that can include many **stories**.

**Story**:
One event or a series of related events about one subject, such as a release or an acquisition. A shared product or company name alone does not connect two events.
_Avoid_: Article, topic

**Development**:
A new fact, correction, change in status, or piece of evidence that materially changes the reader's understanding of a **story**.

**Repeat**:
Coverage that adds no **development** to a **story** in a previous digest.
_Avoid_: Similar article

**Story timeline**:
A dated record of the coverage of one **story** in the reader's digests. Each entry includes a source link.

**Followed story**:
A **story** that the reader explicitly asks QuickRead to monitor for **developments**.

**Correction**:
A **development** that identifies an error in a factual claim in a previous digest.

**Active story**:
A **story** that QuickRead still checks for **developments**.

**Expired story**:
A **story** whose monitoring period has ended. Its **story timeline** remains available.

**Rating**:
The reader's latest judgment of the usefulness of one item in a **Digest**. A rating applies only to that item, even if a later digest covers the same **Story**.

**Rating reason**:
An optional explanation for a **Rating**. It can identify a problem with the item or a preference about the subject.

**Neutral state**:
A digest item has no **Rating** or **Rating reason**. It provides no evidence for or against a preference.

**Explicit preference**:
A lasting instruction that the reader sets or approves. It can specify a topic, subject, publisher, level of detail, priority, or exclusion.

**Non-interest**:
An **Explicit preference** that excludes a subject. A story that matches a non-interest is ineligible even if it matches an interest.
_Avoid_: Low priority

**Learned preference**:
A pattern in the reader's feedback that can change the order of eligible stories within limits. The reader can inspect and reverse its effect.

**Preference suggestion**:
A proposed change to an **Explicit preference**. The change requires the reader's approval.

**Original ranking**:
The order of eligible stories under the topic rules that preceded feedback learning. It provides a reference for evaluation.

**Baseline ranking**:
The order of eligible stories under all current **Explicit preferences**. It excludes **Learned preferences** and is the ranking the reader gets when personalization is off.

**Personalized ranking**:
The order of eligible stories after QuickRead applies **Learned preferences** to the **Baseline ranking**.

**Shadow ranking**:
A ranking that QuickRead calculates for comparison only. It has no effect on the delivered digest.

**Learning reset**:
A fresh start for one or all **Learned preferences**. Earlier **Ratings** remain available for review but no longer contribute to the preferences that the reader reset.

**Learning pause**:
A period when QuickRead keeps **Learned preferences** unchanged and saves new **Ratings** for later use.

**Blind comparison**:
A choice between two stories without information about which ranking favored each story. The reader can select either story, both stories, or neither story, or skip the comparison.

**Supporting story**:
A distinct story with a **Rating** that supports a specific **Learned preference**.

**Weighted agreement**:
The share of relevant evidence that supports a **Learned preference**. The weight of each **Rating** depends on its age and **Rating reason**.

**Shadow run**:
A digest run that uses the **Baseline ranking** for delivery and calculates the **Personalized ranking** for comparison.
