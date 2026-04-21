import pandas as pd
from typing import Dict, List, Optional, Tuple, Any
from config import DEFAULT_WEIGHTS


class ScoreCalculator:
    def __init__(self, subject_weights: Dict[str, float] = None, 
                 component_weights: Dict[str, float] = None,
                 treat_missing_as_zero: bool = True):
        if component_weights is None:
            component_weights = DEFAULT_WEIGHTS
        self.component_weights = component_weights
        self.subject_weights = subject_weights or {}
        self.treat_missing_as_zero = treat_missing_as_zero
    
    def calculate_subject_total(self, df: pd.DataFrame, 
                                subject_prefix: str = None) -> pd.Series:
        result = pd.Series(0.0, index=df.index, dtype=float)
        total_weight = sum(self.component_weights.values())
        
        all_missing_mask = pd.Series(True, index=df.index)
        
        for component, weight in self.component_weights.items():
            if subject_prefix:
                col_name = f'{subject_prefix}_{component}'
            else:
                col_name = component
            
            if col_name in df.columns:
                scores = pd.to_numeric(df[col_name], errors='coerce')
                
                notna_mask = scores.notna()
                all_missing_mask = all_missing_mask & ~notna_mask
                
                if self.treat_missing_as_zero:
                    scores = scores.fillna(0)
                    result += scores * weight
                else:
                    valid_mask = notna_mask
                    result.loc[valid_mask] += scores.loc[valid_mask] * weight
            else:
                if self.treat_missing_as_zero:
                    pass
                else:
                    pass
        
        if total_weight > 0:
            result = result / total_weight
        
        if not self.treat_missing_as_zero:
            result.loc[all_missing_mask] = None
        
        return result.round(2)
    
    def calculate_all_subjects(self, merged_df: pd.DataFrame, 
                                subjects: List[str]) -> Tuple[pd.DataFrame, List[str]]:
        df = merged_df.copy()
        total_columns = []
        
        for subject in subjects:
            total_col = f'{subject}_总评成绩'
            df[total_col] = self.calculate_subject_total(df, subject)
            total_columns.append(total_col)
        
        return df, total_columns
    
    def calculate_overall_average(self, df: pd.DataFrame, 
                                   total_columns: List[str]) -> pd.Series:
        if not total_columns:
            return pd.Series([None] * len(df), index=df.index)
        
        if self.subject_weights:
            weighted_sum = pd.Series(0.0, index=df.index)
            total_weight = 0.0
            
            for col in total_columns:
                subject = col.replace('_总评成绩', '')
                weight = self.subject_weights.get(subject, 1.0)
                
                scores = pd.to_numeric(df[col], errors='coerce')
                valid_mask = scores.notna()
                
                weighted_sum[valid_mask] += scores[valid_mask] * weight
                total_weight += weight
            
            if total_weight > 0:
                result = weighted_sum / total_weight
            else:
                result = pd.Series([None] * len(df), index=df.index)
        else:
            numeric_cols = df[total_columns].apply(pd.to_numeric, errors='coerce')
            result = numeric_cols.mean(axis=1)
        
        return result.round(2)
    
    def process_merged_data(self, merged_df: pd.DataFrame, 
                            subjects: List[str],
                            calculate_overall: bool = True) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        result = merged_df.copy()
        stats = {
            'subjects': subjects,
            'component_weights': self.component_weights,
            'subject_weights': self.subject_weights,
            'subject_totals': [],
            'overall_stats': None,
            'warnings': []
        }
        
        result, total_columns = self.calculate_all_subjects(result, subjects)
        
        empty_subjects = []
        for col in total_columns:
            subject = col.replace('_总评成绩', '')
            scores = pd.to_numeric(result[col], errors='coerce')
            
            valid_count = int(scores.notna().sum())
            missing_count = int(scores.isna().sum())
            
            if valid_count == 0:
                empty_subjects.append(subject)
                stats['warnings'].append({
                    'type': 'empty_subject',
                    'subject': subject,
                    'message': f'科目【{subject}】所有学生成绩为空，综合总评计算时将忽略此科目'
                })
            
            stats['subject_totals'].append({
                'subject': subject,
                'column': col,
                'count': valid_count,
                'missing': missing_count,
                'min': float(scores.min()) if scores.notna().any() else None,
                'max': float(scores.max()) if scores.notna().any() else None,
                'mean': float(scores.mean().round(2)) if scores.notna().any() else None
            })
        
        if calculate_overall and total_columns:
            if empty_subjects:
                stats['warnings'].append({
                    'type': 'overall_with_empty',
                    'message': f'综合总评计算时忽略了 {len(empty_subjects)} 个空科目: {empty_subjects}'
                })
            
            result['综合总评'] = self.calculate_overall_average(result, total_columns)
            
            overall_scores = pd.to_numeric(result['综合总评'], errors='coerce')
            stats['overall_stats'] = {
                'column': '综合总评',
                'count': int(overall_scores.notna().sum()),
                'missing': int(overall_scores.isna().sum()),
                'min': float(overall_scores.min()) if overall_scores.notna().any() else None,
                'max': float(overall_scores.max()) if overall_scores.notna().any() else None,
                'mean': float(overall_scores.mean().round(2)) if overall_scores.notna().any() else None
            }
        
        return result, stats


def parse_weights_config(config_str: str) -> Dict[str, float]:
    weights = {}
    for item in config_str.split(','):
        if ':' in item:
            key, value = item.split(':', 1)
            try:
                weights[key.strip()] = float(value.strip())
            except ValueError:
                pass
    return weights


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='计算加权总评成绩')
    parser.add_argument('-i', '--input', required=True, help='合并后的成绩文件（Excel/CSV）')
    parser.add_argument('-o', '--output', required=True, help='输出文件路径')
    parser.add_argument('-s', '--subjects', nargs='+', required=True, help='科目列表')
    parser.add_argument('--component-weights', type=str, default='平时成绩:0.3,期中成绩:0.3,期末成绩:0.4',
                       help='成绩构成权重（格式：平时成绩:0.3,期中成绩:0.3,期末成绩:0.4）')
    parser.add_argument('--subject-weights', type=str, default=None,
                       help='科目权重（格式：语文:1.0,数学:1.5,英语:1.0）')
    parser.add_argument('--no-overall', action='store_true', help='不计算综合总评')
    args = parser.parse_args()
    
    component_weights = parse_weights_config(args.component_weights)
    subject_weights = parse_weights_config(args.subject_weights) if args.subject_weights else None
    
    if args.input.endswith('.xlsx') or args.input.endswith('.xls'):
        merged_df = pd.read_excel(args.input)
    else:
        merged_df = pd.read_csv(args.input)
    
    calculator = ScoreCalculator(subject_weights=subject_weights, 
                                  component_weights=component_weights)
    
    print(f'计算参数:')
    print(f'  科目: {args.subjects}')
    print(f'  成绩构成权重: {component_weights}')
    if subject_weights:
        print(f'  科目权重: {subject_weights}')
    
    result_df, stats = calculator.process_merged_data(
        merged_df, 
        args.subjects,
        calculate_overall=not args.no_overall
    )
    
    print(f'\n计算结果统计:')
    for sub_stat in stats['subject_totals']:
        print(f'  {sub_stat["subject"]}:')
        print(f'    有效成绩: {sub_stat["count"]}, 缺失: {sub_stat["missing"]}')
        print(f'    范围: {sub_stat["min"]} - {sub_stat["max"]}, 平均分: {sub_stat["mean"]}')
    
    if stats['overall_stats']:
        overall = stats['overall_stats']
        print(f'\n  综合总评:')
        print(f'    有效成绩: {overall["count"]}, 缺失: {overall["missing"]}')
        print(f'    范围: {overall["min"]} - {overall["max"]}, 平均分: {overall["mean"]}')
    
    if args.output.endswith('.xlsx'):
        result_df.to_excel(args.output, index=False, engine='openpyxl')
    else:
        result_df.to_csv(args.output, index=False, encoding='utf-8-sig')
    
    print(f'\n已保存到: {args.output}')
