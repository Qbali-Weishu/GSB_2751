import pandas as pd
import re
from typing import Dict, List, Optional, Any, Tuple
from config import COLUMN_PATTERNS, COLUMN_TYPE_ORDER


class ColumnDetector:
    def __init__(self, patterns: Dict[str, Any] = None, type_order: List[str] = None):
        if patterns is None:
            patterns = COLUMN_PATTERNS
        if type_order is None:
            type_order = COLUMN_TYPE_ORDER
        
        self.patterns = patterns
        self.type_order = type_order
        self._compiled_regex = self._compile_regex_patterns()
    
    def _compile_regex_patterns(self) -> Dict[str, List[re.Pattern]]:
        compiled = {}
        for col_type, pattern_group in self.patterns.items():
            if isinstance(pattern_group, dict) and 'regex' in pattern_group:
                compiled[col_type] = [re.compile(p, re.IGNORECASE) for p in pattern_group['regex']]
            elif isinstance(pattern_group, list):
                compiled[col_type] = [re.compile(p, re.IGNORECASE) for p in pattern_group]
        return compiled
    
    def detect_column_type(self, column_name: str) -> Optional[Tuple[str, str]]:
        col_name_stripped = str(column_name).strip()
        col_name_lower = col_name_stripped.lower()
        
        for col_type in self.type_order:
            if col_type not in self.patterns:
                continue
            
            pattern_group = self.patterns[col_type]
            if not isinstance(pattern_group, dict):
                pattern_group = {'exact': [], 'prefix': [], 'regex': pattern_group}
            
            if 'exact' in pattern_group:
                for exact in pattern_group['exact']:
                    if col_name_stripped == exact or col_name_lower == exact.lower():
                        return (col_type, 'exact')
            
            if 'prefix' in pattern_group:
                for prefix in pattern_group['prefix']:
                    if col_name_lower.startswith(prefix.lower()):
                        return (col_type, 'prefix')
            
            if col_type in self._compiled_regex:
                for pattern in self._compiled_regex[col_type]:
                    if pattern.search(col_name_lower):
                        return (col_type, 'regex')
        
        return None
    
    def detect_all_columns(self, columns: List[str]) -> Dict[str, Tuple[str, str]]:
        mapping = {}
        for col in columns:
            result = self.detect_column_type(col)
            if result:
                mapping[col] = result
        return mapping
    
    def analyze_column_matches(self, columns: List[str]) -> Dict[str, Any]:
        result = {
            'columns': [],
            'conflicts': [],
            'unmatched': [],
            'match_summary': {}
        }
        
        matches_by_type = {}
        
        for col in columns:
            match_result = self.detect_column_type(col)
            col_info = {
                'original': col,
                'matched': match_result is not None,
                'type': None,
                'match_level': None
            }
            
            if match_result:
                col_type, match_level = match_result
                col_info['type'] = col_type
                col_info['match_level'] = match_level
                
                if col_type not in matches_by_type:
                    matches_by_type[col_type] = []
                matches_by_type[col_type].append({
                    'column': col,
                    'match_level': match_level
                })
            else:
                result['unmatched'].append(col)
            
            result['columns'].append(col_info)
        
        for col_type, matches in matches_by_type.items():
            if len(matches) > 1:
                exact_matches = [m for m in matches if m['match_level'] == 'exact']
                
                if len(exact_matches) > 1:
                    result['conflicts'].append({
                        'type': col_type,
                        'level': 'exact_multiple',
                        'columns': [m['column'] for m in exact_matches],
                        'severity': 'error'
                    })
                    selected = exact_matches[0]
                    others = [m for m in matches if m != selected]
                    result['match_summary'][col_type] = {
                        'selected': selected['column'],
                        'selected_level': 'exact',
                        'skipped': [m['column'] for m in others],
                        'skipped_reason': '存在多个精确匹配，选择第一个（建议检查数据）'
                    }
                elif len(exact_matches) == 1:
                    selected = exact_matches[0]
                    others = [m for m in matches if m != selected]
                    
                    if others:
                        result['conflicts'].append({
                            'type': col_type,
                            'level': 'exact_plus_others',
                            'selected': selected['column'],
                            'skipped': [m['column'] for m in others],
                            'severity': 'warning'
                        })
                    
                    result['match_summary'][col_type] = {
                        'selected': selected['column'],
                        'selected_level': 'exact',
                        'skipped': [m['column'] for m in others],
                        'skipped_reason': '精确匹配优先，跳过其他匹配列' if others else None
                    }
                else:
                    result['conflicts'].append({
                        'type': col_type,
                        'level': 'multiple_non_exact',
                        'columns': [m['column'] for m in matches],
                        'severity': 'warning'
                    })
                    selected = matches[0]
                    others = matches[1:]
                    result['match_summary'][col_type] = {
                        'selected': selected['column'],
                        'selected_level': selected['match_level'],
                        'skipped': [m['column'] for m in others],
                        'skipped_reason': '存在多个匹配，选择第一个（建议检查数据）'
                    }
            else:
                result['match_summary'][col_type] = {
                    'selected': matches[0]['column'],
                    'selected_level': matches[0]['match_level'],
                    'skipped': [],
                    'skipped_reason': None
                }
        
        return result
    
    def get_standardized_mapping(self, df: pd.DataFrame, 
                                  raise_on_conflict: bool = True) -> Tuple[Dict[str, str], Dict[str, Any]]:
        columns = list(df.columns)
        analysis = self.analyze_column_matches(columns)
        
        errors = [c for c in analysis['conflicts'] if c['severity'] == 'error']
        if errors and raise_on_conflict:
            error_msg = '\n'.join([
                f"  类型 '{c['type']}' 有 {len(c['columns'])} 个精确匹配: {c['columns']}"
                for c in errors
            ])
            raise ValueError(f"检测到列名冲突（精确匹配不唯一）：\n{error_msg}")
        
        warnings = [c for c in analysis['conflicts'] if c['severity'] == 'warning']
        
        mapping = {}
        for col_type, summary in analysis['match_summary'].items():
            mapping[col_type] = summary['selected']
        
        return mapping, analysis
    
    def standardize_dataframe(self, df: pd.DataFrame, 
                              raise_on_conflict: bool = True,
                              treat_missing_as_zero: bool = False) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        mapping, analysis = self.get_standardized_mapping(df, raise_on_conflict)
        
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
                if treat_missing_as_zero:
                    standardized_df[col] = standardized_df[col].fillna(0)
        
        return standardized_df, analysis
    
    def generate_verification_report(self, df: pd.DataFrame, 
                                      file_name: str = None) -> str:
        lines = []
        lines.append('=' * 70)
        if file_name:
            lines.append(f'列名识别验证报告 - {file_name}')
        else:
            lines.append('列名识别验证报告')
        lines.append('=' * 70)
        lines.append('')
        
        columns = list(df.columns)
        analysis = self.analyze_column_matches(columns)
        
        lines.append('原始列名列表:')
        for i, col in enumerate(columns, 1):
            lines.append(f'  {i}. {col}')
        lines.append('')
        
        lines.append('-' * 70)
        lines.append('列名识别详情')
        lines.append('-' * 70)
        lines.append('')
        
        for col_info in analysis['columns']:
            status = '✓' if col_info['matched'] else '✗'
            col_type = col_info['type'] or '(未识别)'
            match_level = col_info['match_level'] or '-'
            
            lines.append(f'{status} 列名: {col_info["original"]}')
            lines.append(f'    类型: {col_type}')
            if col_info['matched']:
                level_desc = {
                    'exact': '精确匹配',
                    'prefix': '前缀匹配',
                    'regex': '正则匹配'
                }.get(match_level, match_level)
                lines.append(f'    匹配级别: {level_desc}')
            lines.append('')
        
        if analysis['conflicts']:
            lines.append('-' * 70)
            lines.append('冲突警告')
            lines.append('-' * 70)
            lines.append('')
            
            for conflict in analysis['conflicts']:
                severity = '错误' if conflict['severity'] == 'error' else '警告'
                lines.append(f'【{severity}】类型: {conflict["type"]}')
                lines.append(f'    涉及列: {conflict["columns"]}')
                if conflict['severity'] == 'error':
                    lines.append(f'    说明: 存在多个精确匹配，无法自动选择')
                else:
                    lines.append(f'    说明: 存在多个匹配，将选择第一个或根据数据质量选择')
                lines.append('')
        
        if analysis['unmatched']:
            lines.append('-' * 70)
            lines.append('未识别的列')
            lines.append('-' * 70)
            lines.append('')
            for col in analysis['unmatched']:
                lines.append(f'  - {col}')
            lines.append('')
        
        lines.append('-' * 70)
        lines.append('匹配摘要')
        lines.append('-' * 70)
        lines.append('')
        
        for col_type, summary in analysis['match_summary'].items():
            lines.append(f'【{col_type}】')
            lines.append(f'  选中列: {summary["selected"]}')
            lines.append(f'  匹配级别: {summary["selected_level"]}')
            if summary['skipped']:
                lines.append(f'  跳过列: {summary["skipped"]}')
                lines.append(f'  跳过原因: {summary["skipped_reason"]}')
            lines.append('')
        
        lines.append('=' * 70)
        lines.append('报告结束')
        lines.append('=' * 70)
        
        return '\n'.join(lines)
    
    def analyze_file(self, filepath: str) -> Dict[str, Any]:
        if filepath.endswith('.xlsx') or filepath.endswith('.xls'):
            df = pd.read_excel(filepath)
        elif filepath.endswith('.csv'):
            df = pd.read_csv(filepath)
        else:
            raise ValueError(f"不支持的文件格式: {filepath}")
        
        columns = list(df.columns)
        analysis = self.analyze_column_matches(columns)
        
        result = {
            'file_path': filepath,
            'original_columns': columns,
            'analysis': analysis,
            'verification_report': self.generate_verification_report(df, os.path.basename(filepath))
        }
        
        try:
            standardized_df, mapping_info = self.standardize_dataframe(df)
            result['standardized_columns'] = list(standardized_df.columns)
            result['success'] = True
            
            if len(standardized_df) > 0:
                result['sample_data'] = standardized_df.head(3).to_dict(orient='records')
            
        except Exception as e:
            result['success'] = False
            result['error'] = str(e)
        
        return result


def detect_columns_from_file(filepath: str) -> Dict[str, Any]:
    detector = ColumnDetector()
    return detector.analyze_file(filepath)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='检测成绩表列')
    parser.add_argument('file', help='要检测的Excel或CSV文件')
    parser.add_argument('-v', '--verbose', action='store_true', help='显示详细验证报告')
    args = parser.parse_args()
    
    result = detect_columns_from_file(args.file)
    
    print(f'文件: {result["file_path"]}')
    print(f'原始列名: {result["original_columns"]}')
    print()
    
    if args.verbose and 'verification_report' in result:
        print(result['verification_report'])
    else:
        analysis = result['analysis']
        
        print('识别结果:')
        for col_info in analysis['columns']:
            if col_info['matched']:
                level_desc = {
                    'exact': '精确匹配',
                    'prefix': '前缀匹配',
                    'regex': '正则匹配'
                }.get(col_info['match_level'], col_info['match_level'])
                print(f'  {col_info["original"]} -> {col_info["type"]} ({level_desc})')
        
        if analysis['unmatched']:
            print(f'\n未识别的列: {analysis["unmatched"]}')
        
        if analysis['conflicts']:
            print(f'\n冲突:')
            for c in analysis['conflicts']:
                print(f'  {c["type"]}: {c["columns"]}')
        
        if result.get('success'):
            print(f'\n状态: 成功')
        else:
            print(f'\n状态: 失败 - {result.get("error")}')
