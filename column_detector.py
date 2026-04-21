import pandas as pd
import re
from typing import Dict, List, Optional, Any, Tuple
from config import COLUMN_PATTERNS


class ColumnDetector:
    def __init__(self, patterns: Dict[str, List[str]] = None):
        if patterns is None:
            patterns = COLUMN_PATTERNS
        self.patterns = patterns
        self._compiled_patterns = self._compile_patterns()
    
    def _compile_patterns(self) -> Dict[str, List[re.Pattern]]:
        compiled = {}
        for key, patterns in self.patterns.items():
            compiled[key] = [re.compile(p, re.IGNORECASE) for p in patterns]
        return compiled
    
    def detect_column_type(self, column_name: str) -> Optional[str]:
        col_name_lower = str(column_name).strip()
        
        for col_type, patterns in self._compiled_patterns.items():
            for pattern in patterns:
                if pattern.search(col_name_lower):
                    return col_type
        
        return None
    
    def detect_all_columns(self, columns: List[str]) -> Dict[str, str]:
        mapping = {}
        for col in columns:
            col_type = self.detect_column_type(col)
            if col_type:
                mapping[col] = col_type
        return mapping
    
    def get_standardized_mapping(self, df: pd.DataFrame) -> Dict[str, str]:
        columns = list(df.columns)
        detected = self.detect_all_columns(columns)
        
        reverse_mapping = {}
        for original_col, col_type in detected.items():
            if col_type not in reverse_mapping:
                reverse_mapping[col_type] = original_col
            else:
                reverse_mapping[col_type] = self._resolve_conflict(
                    original_col, reverse_mapping[col_type], df
                )
        
        return reverse_mapping
    
    def _resolve_conflict(self, col1: str, col2: str, df: pd.DataFrame) -> str:
        col1_numeric = pd.to_numeric(df[col1], errors='coerce').notna().sum()
        col2_numeric = pd.to_numeric(df[col2], errors='coerce').notna().sum()
        
        if col1_numeric > col2_numeric:
            return col1
        elif col2_numeric > col1_numeric:
            return col2
        else:
            return col2 if len(col2) < len(col1) else col1
    
    def standardize_dataframe(self, df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, str]]:
        mapping = self.get_standardized_mapping(df)
        
        rename_dict = {}
        for standard_name, original_name in mapping.items():
            rename_dict[original_name] = standard_name
        
        standardized_df = df.rename(columns=rename_dict)
        
        required_cols = ['student_id', 'student_name', '平时成绩', '期中成绩', '期末成绩']
        missing_cols = [col for col in required_cols if col not in standardized_df.columns]
        
        if missing_cols:
            raise ValueError(f"无法识别必需的列: {missing_cols}。请检查文件格式。")
        
        for col in ['平时成绩', '期中成绩', '期末成绩']:
            if col in standardized_df.columns:
                standardized_df[col] = pd.to_numeric(standardized_df[col], errors='coerce')
        
        return standardized_df, rename_dict
    
    def analyze_file(self, filepath: str) -> Dict[str, Any]:
        if filepath.endswith('.xlsx') or filepath.endswith('.xls'):
            df = pd.read_excel(filepath)
        elif filepath.endswith('.csv'):
            df = pd.read_csv(filepath)
        else:
            raise ValueError(f"不支持的文件格式: {filepath}")
        
        result = {
            'file_path': filepath,
            'original_columns': list(df.columns),
            'column_mapping': {},
            'missing_required': [],
            'sample_data': {}
        }
        
        try:
            standardized_df, mapping = self.standardize_dataframe(df)
            result['column_mapping'] = {v: k for k, v in mapping.items()}
            result['standardized_columns'] = list(standardized_df.columns)
            
            if len(standardized_df) > 0:
                result['sample_data'] = standardized_df.head(3).to_dict(orient='records')
            
            required_cols = ['student_id', 'student_name', '平时成绩', '期中成绩', '期末成绩']
            result['missing_required'] = [col for col in required_cols 
                                          if col not in standardized_df.columns]
            
        except Exception as e:
            result['error'] = str(e)
        
        return result


def detect_columns_from_file(filepath: str) -> Dict[str, Any]:
    detector = ColumnDetector()
    return detector.analyze_file(filepath)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='检测成绩表列')
    parser.add_argument('file', help='要检测的Excel或CSV文件')
    args = parser.parse_args()
    
    result = detect_columns_from_file(args.file)
    
    print(f'文件: {result["file_path"]}')
    print(f'原始列名: {result["original_columns"]}')
    
    if 'error' in result:
        print(f'错误: {result["error"]}')
    else:
        print(f'列映射:')
        for original, standard in result['column_mapping'].items():
            print(f'  {original} -> {standard}')
        
        if result['missing_required']:
            print(f'缺失列: {result["missing_required"]}')
        else:
            print('所有必需列已识别')
        
        if result['sample_data']:
            print('\n示例数据:')
            for row in result['sample_data']:
                print(f'  {row}')
