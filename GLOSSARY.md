# Chatbox RAG

A course-scoped Retrieval-Augmented Generation (RAG) learning assistant where teachers manage course materials and enrolled students ask grounded questions about their courses.

## Language

### Identity & Access

**User**:
An authenticated person in the system, uniquely identified by email and assigned a single **Role** (`ADMIN`, `TEACHER`, or `STUDENT`) along with a generated `user_code`.
_Avoid_: Account, member, profile

**Admin**:
A **User** with system-wide privileges to manage **User**s, **Course**s, **Enrollment**s, **Document**s, and **Bulk Import**s across all **Course**s.
_Avoid_: Superuser, staff

**Teacher**:
A **User** assigned to teach one or more **Course**s, permitted to manage **Document**s and chat only within their assigned **Course**s.
_Avoid_: Instructor, lecturer

**Student**:
A **User** enrolled in one or more **Course**s via **Enrollment**, permitted to view and chat only within their enrolled **Course**s.
_Avoid_: Learner, member

### Courses & Knowledge

**Course**:
An academic class uniquely identified by its course `code`, taught by one or more **Teacher**s and attended by **Student**s through **Enrollment**s.
_Avoid_: Class, subject

**Enrollment**:
The membership link between a **Student** and a **Course**, granting that **Student** read and chat access to the **Course**'s knowledge base.
_Avoid_: Membership, registration

**Document**:
A course material file (e.g., PDF, DOCX) uploaded by an **Admin** or assigned **Teacher** into a specific **Course** to be indexed for RAG retrieval. Uniquely identified within its **Course** by content checksum while active (`PENDING`, `PROCESSING`, or `READY`); terminal failure (`FAILED`) clears its checksum so the same file can be re-uploaded.
_Avoid_: File, attachment, knowledge item

**Bulk Import**:
An **Admin** Excel upload operation that upserts **User**s, **Course**s, or **Course** assignments/**Enrollment**s in batch, committing valid rows atomically and returning per-row validation errors for invalid rows.
_Avoid_: Sync, batch upload

### Chat & Retrieval

**Chat Session**:
A conversation thread belonging to a single **User** and scoped to a single **Course**; messages cannot be posted across **Course** boundaries into an existing **Chat Session**.
_Avoid_: Thread, conversation, room

**Chat Message**:
A single turn within a **Chat Session**, authored by either `'user'` or `'ai'`, ordered chronologically and retrieved via cursor pagination.
_Avoid_: Prompt, reply, history item

