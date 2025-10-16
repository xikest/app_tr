import logging
import os
from pathlib import Path
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq


class ParquetHandler:
    def __init__(self, bucket_name, credentials_file=None):
        """
        :param credentials_file: (로컬 모드에서는 사용하지 않음. 호환성 유지를 위해 파라미터만 유지)
        :param bucket_name: 로컬 기준 디렉터리(예: './data' 또는 '/tmp/parquet')
        """
        self.base_dir = Path(bucket_name)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        if credentials_file:
            logging.info("로컬 모드: credentials_file 인자는 무시됩니다 (호환성 유지용).")
        logging.info(f"로컬 모드로 동작합니다. 기준 디렉터리: {self.base_dir.resolve()}")

    def read_parquet_from_gcs(self, file_name, columns=None):
        """
        로컬 디렉터리에서 Parquet 파일을 읽어오는 메소드.

        :param file_name: 파일 경로 (기준 디렉터리 기준 하위 경로 포함 가능)
        :param columns: 읽을 컬럼 목록 (선택적)
        :return: Pandas DataFrame
        """
        file_path = self.base_dir / file_name
        if not file_path.exists():
            raise FileNotFoundError(f"Parquet 파일이 존재하지 않습니다: {file_path}")

        table = pq.read_table(file_path, columns=columns)
        return table.to_pandas()

    def save_parquet_to_gcs(self, file_name, df):
        """
        Pandas DataFrame을 Parquet 파일로 변환하여 로컬에 저장하는 메소드.

        :param file_name: 파일 경로 (기준 디렉터리 기준 하위 경로 포함 가능)
        :param df: 저장할 Pandas DataFrame
        """
        file_path = self.base_dir / file_name
        file_path.parent.mkdir(parents=True, exist_ok=True)

        table = pa.Table.from_pandas(df)
        tmp_path = file_path.with_suffix(file_path.suffix + ".tmp")
        pq.write_table(table, tmp_path)
        os.replace(tmp_path, file_path)


    def upsert_parquet_to_gcs(self, file_name, new_df, key_columns=None):
        """
        로컬 Parquet 파일을 읽고, 새로운 데이터를 추가/병합(upsert)하여 저장.
        파일이 없으면 새로 생성.

        :param file_name: 파일 경로 (기준 디렉터리 기준 하위 경로 포함 가능)
        :param new_df: 추가/병합할 Pandas DataFrame
        :param key_columns: 병합 키 컬럼 리스트 (없으면 단순 append). 기본값: new_df의 모든 컬럼
        """
        if key_columns is None:
            key_columns = list(new_df.columns)

        file_path = self.base_dir / file_name

        try:
            if file_path.exists():
                existing_df = self.read_parquet_from_gcs(file_name)
                if key_columns:
                    combined_df = pd.concat([existing_df, new_df], ignore_index=True)
                    combined_df.drop_duplicates(subset=key_columns, keep='last', inplace=True)
                else:
                    combined_df = pd.concat([existing_df, new_df], ignore_index=True)
            else:
                combined_df = new_df

            self.save_parquet_to_gcs(file_name, combined_df)
            logging.info(f"Parquet file '{file_path}' updated successfully (local).")

        except Exception as e:
            logging.error(f"Error in upsert_parquet_to_gcs: {e}")
            raise
