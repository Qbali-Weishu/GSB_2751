import pandas as pd
import os
from typing import List, Dict, Optional, Tuple, Any
from column_detector import ColumnDetector


class DataMerger:
    def __init__(self, 
                 exclude_patterns: List[str] = None,
                 subject_mappings: Dict[str, str] = None,
                 raise_on_conflict: bool = True,
                 treat_missing_as_zero: bool = False):
        self.detector = ColumnDetector()
        self.exclude_patterns = exclude_patterns or []
        self.subject_mappings = subject_mappings or {}
        self.raise_on_conflict = raise_on_conflict
        self.treat_missing_as_zero = treat_missing_as_zero
        
        self._verification_reports: List[str] = []
    
    def _should_exclude(self, filename: str) -> bool:
        for pattern in self.exclude_patterns:
            if pattern.lower() in filename.lower():
                return True
        return False
    
    def _get_subject_name(self, filepath: str, filename: str) -> str:
        basename = os.path.splitext(filename)[0]
        
        for key, value in self.subject_mappings.items():
            key_lower = key.lower()
            filename_lower = filename.lower()
            basename_lower = basename.lower()
            
            if key_lower == filename_lower:
                return value
            
            if key_lower == basename_lower:
                return value
            
            if key_lower in filename_lower:
                return value
            
            if key_lower in basename_lower:
                return value
            
            if filename_lower in key_lower:
                return value
        
        return self._extract_subject_name(basename)
    
    def _extract_subject_name(self, name_without_ext: str) -> str:
        keywords = ['成绩表', '成绩', '分数', '考试', '期末', '期中', '总评']
        for kw in keywords:
            if kw in name_without_ext:
                name_without_ext = name_without_ext.replace(kw, '')
        
        return name_without_ext.strip() if name_without_ext.strip() else '未知科目'
    
    def read_and_standardize(self, filepath: str) -> Tuple[pd.DataFrame, str, Dict[str, Any]]:
        filename = os.path.basename(filepath)
        
        if self._should_exclude(filename):
            return None, None, {'excluded': True, 'reason': '匹配排除模式'}
        
        subject_name = self._get_subject_name(filepath, filename)
        
        if filepath.endswith('.xlsx') or filepath.endswith('.xls'):
            df = pd.read_excel(filepath)
        elif filepath.endswith('.csv'):
            df = pd.read_csv(filepath)
        else:
            raise ValueError(f"不支持的文件格式: {filepath}")
        
        verification_report = self.detector.generate_verification_report(df, filename)
        self._verification_reports.append(verification_report)
        
        try:
            standardized_df, analysis = self.detector.standardize_dataframe(
                df, 
                raise_on_conflict=self.raise_on_conflict,
                treat_missing_as_zero=self.treat_missing_as_zero
            )
            
            info = {
                'file': filename,
                'subject': subject_name,
                'rows': len(df),
                'original_columns': list(df.columns),
                'standardized_columns': list(standardized_df.columns),
                'analysis': analysis,
                'verification_report': verification_report
            }
            
            return standardized_df, subject_name, info
            
        except Exception as e:
            return None, None, {
                'file': filename,
                'error': str(e),
                'verification_report': verification_report
            }
    
    def get_verification_reports(self) -> List[str]:
        return self._verification_reports
    
    def merge_dataframes(self, dataframes: List[Tuple[pd.DataFrame, str]], 
                          match_by: str = 'auto') -> Tuple[pd.DataFrame, Dict[str, Any]]:
        if not dataframes:
            raise ValueError("没有可合并的数据")
        
        merge_info = {
            'total_files': len(dataframes),
            'subjects': [],
            'match_key': None,
            'total_students': 0,
            'matched_students': 0,
            'unmatched_students': [],
            'missing_scores': []
        }
        
        key_columns = []
        for df, subject in dataframes:
            if 'student_id' in df.columns:
                key_columns.append('student_id')
            if 'student_name' in df.columns:
                key_columns.append('student_name')
        
        if match_by == 'auto':
            if all('student_id' in df.columns for df, _ in dataframes):
                match_key = 'student_id'
            elif all('student_name' in df.columns for df, _ in dataframes):
                match_key = 'student_name'
            else:
                raise ValueError("无法自动确定匹配键，请确保所有文件都包含学号或姓名列")
        else:
            match_key = match_by
            if not all(match_key in df.columns for df, _ in dataframes):
                raise ValueError(f"指定的匹配键 '{match_key}' 不存在于所有文件中")
        
        merge_info['match_key'] = match_key
        
        result_df = None
        all_students = set()
        
        for df, subject in dataframes:
            merge_info['subjects'].append(subject)
            
            df = df.copy()
            df[match_key] = df[match_key].astype(str).str.strip()
            
            rename_dict = {}
            for col in ['平时成绩', '期中成绩', '期末成绩']:
                if col in df.columns:
                    new_col = f'{subject}_{col}'
                    rename_dict[col] = new_col
            
            df = df.rename(columns=rename_dict)
            
            current_students = set(df[match_key].unique())
            all_students.update(current_students)
            
            if result_df is None:
                result_df = df
            else:
                result_df = result_df.merge(
                    df, 
                    on=[match_key] + (['student_name'] if 'student_name' in df.columns 
                                      and match_key != 'student_name' else []),
                    how='outer'
                )
        
        merge_info['total_students'] = len(all_students)
        
        for df, subject in dataframes:
            subject_students = set(df[match_key].astype(str).str.strip())
            unmatched = all_students - subject_students
            if unmatched:
                merge_info['unmatched_students'].append({
                    'subject': subject,
                    'missing_students': list(unmatched)
                })
        
        if result_df is not None:
            merge_info['matched_students'] = len(result_df)
            
            for col in result_df.columns:
                if any(kw in col for kw in ['平时成绩', '期中成绩', '期末成绩']):
                    missing_count = result_df[col].isna().sum()
                    if missing_count > 0:
                        merge_info['missing_scores'].append({
                            'column': col,
                            'missing_count': int(missing_count)
                        })
        
        return result_df, merge_info
    
    def process_folder(self, folder_path: str, 
                       file_patterns: List[str] = None,
                       match_by: str = 'auto') -> Tuple[pd.DataFrame, Dict[str, Any]]:
        if not os.path.exists(folder_path):
            raise ValueError(f"文件夹不存在: {folder_path}")
        
        if file_patterns is None:
            file_patterns = ['*.xlsx', '*.xls', '*.csv']
        
        files = []
        for pattern in file_patterns:
            from glob import glob
            files.extend(glob(os.path.join(folder_path, pattern)))
        
        if not files:
            raise ValueError(f"在文件夹 '{folder_path}' 中没有找到支持的文件格式")
        
        dataframes = []
        file_info = []
        
        for filepath in sorted(files):
            df, subject, info = self.read_and_standardize(filepath)
            
            if info.get('excluded'):
                file_info.append(info)
                continue
            
            if df is not None and subject is not None:
                dataframes.append((df, subject))
                file_info.append(info)
            else:
                file_info.append(info)
        
        if not dataframes:
            errors = [f.get('error') for f in file_info if f.get('error')]
            if errors:
                raise ValueError(f"读取文件失败: {errors[0]}")
            else:
                raise ValueError("没有成功读取任何文件（可能被全部排除）")
        
        merged_df, merge_info = self.merge_dataframes(dataframes, match_by)
        
        merge_info['files_processed'] = file_info
        merge_info['verification_reports'] = self.get_verification_reports()
        
        return merged_df, merge_info
    
    def save_merged_data(self, df: pd.DataFrame, output_path: str) -> str:
        if output_path.endswith('.xlsx'):
            df.to_excel(output_path, index=False, engine='openpyxl')
        elif output_path.endswith('.csv'):
            df.to_csv(output_path, index=False, encoding='utf-8-sig')
        else:
            output_path = output_path + '.xlsx'
            df.to_excel(output_path, index=False, engine='openpyxl')
        
        return output_path


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='合并多个成绩表')
    parser.add_argument('-i', '--input', required=True, help='包含成绩文件的文件夹路径')
    parser.add_argument('-o', '--output', required=True, help='输出文件路径')
    parser.add_argument('--match-by', default='auto', 
                       choices=['auto', 'student_id', 'student_name'],
                       help='匹配键（auto=自动选择）')
    parser.add_argument('--exclude', nargs='+', default=['验证基准数据'],
                       help='要排除的文件名模式')
    parser.add_argument('--subject-map', type=str, default=None,
                       help='科目名映射，格式："语文成绩表.xlsx:语文,数学成绩表:数学"')
    parser.add_argument('--no-conflict-error', action='store_true',
                       help='冲突时不报错，改为警告')
    parser.add_argument('--missing-as-zero', action='store_true',
                       help='缺考成绩按0分计算')
    parser.add_argument('-v', '--verbose', action='store_true',
                       help='显示详细的列名识别报告')
    args = parser.parse_args()
    
    subject_mappings = {}
    if args.subject_map:
        for item in args.subject_map.split(','):
            if ':' in item:
                key, value = item.split(':', 1)
                subject_mappings[key.strip()] = value.strip()
    
    merger = DataMerger(
        exclude_patterns=args.exclude,
        subject_mappings=subject_mappings,
        raise_on_conflict=not args.no_conflict_error,
        treat_missing_as_zero=args.missing_as_zero
    )
    
    print(f'开始处理文件夹: {args.input}')
    merged_df, info = merger.process_folder(args.input, match_by=args.match_by)
    
    if args.verbose and 'verification_reports' in info:
        for report in info['verification_reports']:
            print('\n' + '=' * 70)
            print(report)
            print('=' * 70 + '\n')
    
    print(f'\n合并结果:')
    print(f'  处理文件数: {info["total_files"]}')
    print(f'  科目: {info["subjects"]}')
    print(f'  匹配键: {info["match_key"]}')
    print(f'  学生总数: {info["total_students"]}')
    print(f'  匹配学生数: {info["matched_students"]}')
    
    if info['unmatched_students']:
        print(f'\n  未匹配的学生:')
        for item in info['unmatched_students']:
            print(f'    {item["subject"]}: {len(item["missing_students"])} 人')
    
    if info['missing_scores']:
        print(f'\n  缺失的成绩:')
        for item in info['missing_scores']:
            print(f'    {item["column"]}: {item["missing_count"]} 个')
    
    output_path = merger.save_merged_data(merged_df, args.output)
    print(f'\n已保存到: {output_path}')
