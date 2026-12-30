import os

from botocore.exceptions import ClientError

from .db import migrate
from .evidence import bucket

if __name__ == "__main__":
    migrate()
    if os.getenv("S3_ENDPOINT"):
        client = bucket()
        name = os.environ["S3_BUCKET"]
        try:
            client.head_bucket(Bucket=name)
        except ClientError as e:
            if e.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
                raise
            client.create_bucket(Bucket=name)
        client.put_bucket_versioning(
            Bucket=name, VersioningConfiguration={"Status": "Enabled"}
        )
