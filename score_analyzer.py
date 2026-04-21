import pandas as pd
from typing import Dict, List, Optional, Tuple, Any
from config import SCORE_RANGES, FAIL_THRESHOLD


class ScoreAnalyzer:
    def __init__(self, score_ranges: List[Tuple[int, int, str]] = None, 
                 fail_threshold: int = None):
        if score_ranges is None:
            score_ranges = SCORE_RANGES
        if fail_threshold is None:
            fail_threshold = FAIL_THRESHOLD
        
        self.score_ranges = score_ranges
        self.fail_threshold = fail_threshold
    
    def categorize_score(self, score: float) -> Optional[str]:
        if pd.isna(score):
            return None
        
        for min_score, max_score, category in self.score_ranges:
            if min_score <= score <= max_score:
                return category
        
        return '超出范围'
    
    def analyze_column(self, df: pd.DataFrame, 
                       column_name: str) -> Dict[str, Any]:
        if column_name not in df.columns:
            return {
                'column': column_name,
                'error': f'列 {column_name} 不存在'
            }
        
        scores = pd.to_numeric(df[column_name], errors='coerce')
        valid_scores = scores[scores.notna()]
        
        distribution = {}
        for min_score, max_score, category in self.score_ranges:
            count = ((valid_scores >= min_score) & (valid_scores <= max_score)).sum()
            distribution[category] = int(count)
        
        fail_count = (valid_scores < self.fail_threshold).sum()
        
        result = {
            'column': column_name,
            'total': len(df),
            'valid_count': int(valid_scores.count()),
            'missing_count': int(scores.isna().sum()),
            'distribution': distribution,
            'fail_count': int(fail_count),
            'fail_rate': round(fail_count / valid_scores.count(), 4) if valid_scores.count() > 0 else 0.0,
            'min': float(valid_scores.min()) if len(valid_scores) > 0 else None,
            'max': float(valid_scores.max()) if len(valid_scores) > 0 else None,
            'mean': float(valid_scores.mean().round(2)) if len(valid_scores) > 0 else None,
            'median': float(valid_scores.median().round(2)) if len(valid_scores) > 0 else None
        }
        
        return result
    
    def get_fail_students(self, df: pd.DataFrame, 
                          score_columns: List[str],
                          id_column: str = 'student_id',
                          name_column: str = 'student_name') -> pd.DataFrame:
        fail_records = []
        
        for col in score_columns:
            if col not in df.columns:
                continue
            
            scores = pd.to_numeric(df[col], errors='coerce')
            fail_mask = scores < self.fail_threshold
            
            if fail_mask.any():
                fail_df = df[fail_mask].copy()
                
                for idx in fail_df.index:
                    student_id = fail_df.loc[idx, id_column] if id_column in fail_df.columns else None
                    student_name = fail_df.loc[idx, name_column] if name_column in fail_df.columns else None
                    score = float(scores[idx]) if pd.notna(scores[idx]) else None
                    
                    fail_records.append({
                        '学号': student_id,
                        '姓名': student_name,
                        '科目': col.replace('_总评成绩', ''),
                        '成绩': score,
                        '阈值': self.fail_threshold
                    })
        
        if fail_records:
            result_df = pd.DataFrame(fail_records)
            result_df = result_df.sort_values(['学号', '科目'])
            return result_df
        
        return pd.DataFrame(columns=['学号', '姓名', '科目', '成绩', '阈值'])
    
    def analyze_all_scores(self, df: pd.DataFrame, 
                           score_columns: List[str]) -> Dict[str, Any]:
        result = {
            'score_ranges': [{'min': r[0], 'max': r[1], 'category': r[2]} 
                            for r in self.score_ranges],
            'fail_threshold': self.fail_threshold,
            'columns': [],
            'summary': {}
        }
        
        total_valid = 0
        total_fail = 0
        
        for col in score_columns:
            col_analysis = self.analyze_column(df, col)
            result['columns'].append(col_analysis)
            
            if 'error' not in col_analysis:
                total_valid += col_analysis['valid_count']
                total_fail += col_analysis['fail_count']
        
        result['summary'] = {
            'total_columns_analyzed': len([c for c in result['columns'] if 'error' not in c]),
            'total_valid_scores': total_valid,
            'total_fail_scores': total_fail,
            'overall_fail_rate': round(total_fail / total_valid, 4) if total_valid > 0 else 0.0
        }
        
        return result
    
    def generate_report_text(self, analysis_result: Dict[str, Any],
                             fail_students_df: Optional[pd.DataFrame] = None) -> str:
        lines = []
        
        lines.append('=' * 60)
        lines.append('成绩分析报告')
        lines.append('=' * 60)
        lines.append('')
        
        lines.append(f'分数段定义:')
        for r in analysis_result['score_ranges']:
            lines.append(f'  {r["category"]}')
        lines.append(f'不及格阈值: {analysis_result["fail_threshold"]}分')
        lines.append('')
        
        lines.append('-' * 60)
        lines.append('各分数列分析')
        lines.append('-' * 60)
        lines.append('')
        
        for col_analysis in analysis_result['columns']:
            if 'error' in col_analysis:
                lines.append(f'【{col_analysis["column"]}】')
                lines.append(f'  错误: {col_analysis["error"]}')
                lines.append('')
                continue
            
            col_name = col_analysis["column"]
            lines.append(f'【{col_name}】')
            lines.append(f'  有效成绩: {col_analysis["valid_count"]} 人')
            lines.append(f'  缺失成绩: {col_analysis["missing_count"]} 人')
            lines.append('')
            lines.append(f'  统计数据:')
            lines.append(f'    最低分: {col_analysis["min"]}')
            lines.append(f'    最高分: {col_analysis["max"]}')
            lines.append(f'    平均分: {col_analysis["mean"]}')
            lines.append(f'    中位数: {col_analysis["median"]}')
            lines.append('')
            lines.append(f'  分数段分布:')
            for category, count in col_analysis['distribution'].items():
                total = col_analysis['valid_count']
                percentage = round(count / total * 100, 1) if total > 0 else 0
                lines.append(f'    {category}: {count} 人 ({percentage}%)')
            lines.append('')
            lines.append(f'  不及格情况:')
            lines.append(f'    不及格人数: {col_analysis["fail_count"]} 人')
            lines.append(f'    不及格率: {col_analysis["fail_rate"] * 100:.1f}%')
            lines.append('')
        
        lines.append('-' * 60)
        lines.append('汇总统计')
        lines.append('-' * 60)
        lines.append('')
        summary = analysis_result['summary']
        lines.append(f'分析列数: {summary["total_columns_analyzed"]}')
        lines.append(f'有效成绩总数: {summary["total_valid_scores"]}')
        lines.append(f'不及格总数: {summary["total_fail_scores"]}')
        lines.append(f'总体不及格率: {summary["overall_fail_rate"] * 100:.1f}%')
        lines.append('')
        
        if fail_students_df is not None and len(fail_students_df) > 0:
            lines.append('-' * 60)
            lines.append('不及格学生预警名单')
            lines.append('-' * 60)
            lines.append('')
            
            unique_students = fail_students_df.groupby(['学号', '姓名']).size()
            lines.append(f'共有 {len(unique_students)} 名学生存在不及格科目，不及格记录共 {len(fail_students_df)} 条')
            lines.append('')
            
            lines.append(f'{"学号":<15} {"姓名":<10} {"科目":<10} {"成绩":<8} {"状态":<8}')
            lines.append('-' * 60)
            
            for _, row in fail_students_df.iterrows():
                status = '不及格' if row['成绩'] < self.fail_threshold else ''
                lines.append(f'{str(row["学号"]):<15} {str(row["姓名"]):<10} {str(row["科目"]):<10} {row["成绩"]:<8.1f} {status:<8}')
            
            lines.append('')
        
        lines.append('=' * 60)
        lines.append('报告结束')
        lines.append('=' * 60)
        
        return '\n'.join(lines)
    
    def save_report(self, analysis_result: Dict[str, Any],
                    fail_students_df: pd.DataFrame,
                    output_path: str,
                    report_text: str = None) -> Tuple[str, str]:
        if report_text is None:
            report_text = self.generate_report_text(analysis_result, fail_students_df)
        
        base_path = output_path.rsplit('.', 1)[0] if '.' in output_path else output_path
        
        text_report_path = base_path + '_分析报告.txt'
        with open(text_report_path, 'w', encoding='utf-8') as f:
            f.write(report_text)
        
        excel_report_path = base_path + '_不及格预警.xlsx'
        if len(fail_students_df) > 0:
            fail_students_df.to_excel(excel_report_path, index=False, engine='openpyxl')
        
        return text_report_path, excel_report_path


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='成绩分析与预警')
    parser.add_argument('-i', '--input', required=True, help='包含成绩的文件（Excel/CSV）')
    parser.add_argument('-o', '--output', required=True, help='输出文件基础路径')
    parser.add_argument('-c', '--columns', nargs='+', required=True, 
                       help='要分析的成绩列名（如：语文_总评成绩 数学_总评成绩）')
    parser.add_argument('--fail-threshold', type=int, default=60, help='不及格阈值')
    parser.add_argument('--id-column', default='student_id', help='学号列名')
    parser.add_argument('--name-column', default='student_name', help='姓名列名')
    args = parser.parse_args()
    
    if args.input.endswith('.xlsx') or args.input.endswith('.xls'):
        df = pd.read_excel(args.input)
    else:
        df = pd.read_csv(args.input)
    
    analyzer = ScoreAnalyzer(fail_threshold=args.fail_threshold)
    
    print('开始成绩分析...')
    print(f'  分析列: {args.columns}')
    print(f'  不及格阈值: {args.fail_threshold}分')
    
    analysis_result = analyzer.analyze_all_scores(df, args.columns)
    fail_students_df = analyzer.get_fail_students(
        df, args.columns, args.id_column, args.name_column
    )
    
    report_text = analyzer.generate_report_text(analysis_result, fail_students_df)
    print('\n' + report_text)
    
    text_path, excel_path = analyzer.save_report(
        analysis_result, fail_students_df, args.output, report_text
    )
    
    print(f'\n报告已保存:')
    print(f'  文本报告: {text_path}')
    if len(fail_students_df) > 0:
        print(f'  Excel预警: {excel_path}')
