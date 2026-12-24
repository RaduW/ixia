# A document is added to a claim

A customer sends a police report. Three services take part, and the last two only through Kafka:

```mermaid
sequenceDiagram
  participant U as client
  participant D as document-provider
  participant K as Kafka
  participant C as claims
  participant I as integration
  U->>D: POST document
  D->>D: store the file and the row
  D-->>U: 201 Created
  D->>K: DocumentAdded
  K->>C: DocumentAdded
  C->>K: DocumentModified
  K->>I: DocumentModified
  I->>I: log line
```

## 1. The claim

The newest open claim. The next steps use its number.

```sql
-- @database smarty
-- @view first
-- @name newest
-- > @claim = $[0].claim_number
select claim_number, status, description, estimated_amount
from claims.claims
where status = 'OPEN'
order by created_at desc
limit 1
```

## 2. Add a document

Press ▶ to upload the report, a file of this study, to smarty-document-provider.

```http
@documents = {{service.smarty-document-provider}}

### Upload a police report
# @name upload
POST {{documents}}/api/claims/{{claim}}/documents
Content-Type: multipart/form-data; boundary=vivarium

--vivarium
Content-Disposition: form-data; name="documentType"

POLICE_REPORT
--vivarium
Content-Disposition: form-data; name="uploadedBy"

vivarium-tour
--vivarium
Content-Disposition: form-data; name="file"; filename="police-report.txt"
Content-Type: text/plain

< police-report.txt
--vivarium--

> @document = $.id
```

## 3. What happened

The call, the new row and the two Kafka messages, as they arrive:

```events
hide: $.phase == "STARTED"
show: $.type == "http" and $.method == "POST" and $.url contains "{{claim}}/documents"
show: $.type == "db" and $.table == "documents" and $.after.claim_number == "{{claim}}"
show: $.type == "kafka" and $.key == "{{claim}}"
else: hide
```

## 4. The row

After the upload, ↻ runs this query and the next one again.

```sql
-- @database smarty
select document_type, file_name, status, uploaded_by, created_at
from document_provider.documents
where claim_number = '{{claim}}'
order by created_at desc
limit 5
```

## 5. The file

```sql
-- @bucket docs = mock-smarty/claim-documents/{{claim}}/
select split_part(key, '/', 3) as file, size, last_modified
from docs
order by last_modified desc
limit 5
```

The row and the file agree: the document is stored, and everyone who needs to know has been told.
