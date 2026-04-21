import os
import sys
import argparse
from typing import Dict, List, Optional, Tuple
import pandas as pd

from config import DEFAULT_WEIGHTS, COLUMN_PATTERNS, COLUMN_TYPE_ORDER
from data_generator import generate_subject_files, generate_verification_report, COLUMN_NAME_VARIATIONS
from data_merger import DataMerger
from score_calculator import ScoreCalculator, parse_weights_config
from score_analyzer import ScoreAnalyzer
from column_detector import ColumnDetector


def run_generate(args):
    print('=' * 70)
    print('模拟成绩表生成模式')
    print('=' * 70)
    print()
    
    output_dir = args.output
    student_count = args.count
    subjects = args.subjects
    vary_columns = not args.no_vary
    generate_verify = args.verify
    
    print(f'参数配置:')
    print(f'  输出目录: {output_dir}')
    print(f'  学生数量: {student_count}')
    print(f'  科目: {subjects}')
    print(f'  随机列名: {"是" if vary_columns else "否"}')
    print(f'  生成验证数据: {"是" if generate_verify else "否"}')
    print()
    
    os.makedirs(output_dir, exist_ok=True)
    
    if generate_verify:
        verify_subdir = os.path.join(output_dir, '_验证基准')
        os.makedirs(verify_subdir, exist_ok=True)
        print('生成验证基准数据...')
        base_df = generate_verification_report(verify_subdir, student_count, DEFAULT_WEIGHTS)
        print(f'  已生成 {len(base_df)} 条学生记录')
        print()
    
    print('开始生成成绩文件...')
    files = generate_subject_files(
        output_dir=output_dir,
        student_count=student_count,
        subjects=subjects,
        vary_columns=vary_columns
    )
    
    print()
    print('生成完成!')
    print(f'  共生成 {len(files)} 个成绩文件')
    for subject, path in files.items():
        print(f'    {subject}: {os.path.basename(path)}')
    
    if generate_verify:
        print(f'\n  验证基准数据已保存到: {verify_subdir}/')
    
    return 0


def run_process(args):
    print('=' * 70)
    print('成绩处理模式')
    print('=' * 70)
    print()
    
    input_dir = args.input
    output_prefix = args.output
    match_by = args.match_by
    fail_threshold = args.fail_threshold
    component_weights = parse_weights_config(args.component_weights)
    subject_weights = parse_weights_config(args.subject_weights) if args.subject_weights else None
    
    exclude_patterns = ['_验证基准', '验证基准数据', '_verify']
    if args.exclude:
        exclude_patterns.extend(args.exclude)
    
    subject_mappings = {}
    if args.subject_map:
        for item in args.subject_map.split(','):
            if ':' in item:
                key, value = item.split(':', 1)
                subject_mappings[key.strip()] = value.strip()
    
    print(f'参数配置:')
    print(f'  输入目录: {input_dir}')
    print(f'  输出前缀: {output_prefix}')
    print(f'  匹配键: {match_by}')
    print(f'  不及格阈值: {fail_threshold}分')
    print(f'  成绩构成权重: {component_weights}')
    treat_missing_as_zero = not args.no_missing_as_zero
    print(f'  缺考按0分处理: {"是（默认）" if treat_missing_as_zero else "否（忽略缺失）"}')
    print(f'  列名冲突报错: {"是" if not args.no_conflict_error else "否（警告）"}')
    if subject_weights:
        print(f'  科目权重: {subject_weights}')
    if subject_mappings:
        print(f'  科目映射: {subject_mappings}')
    print()
    
    if not os.path.exists(input_dir):
        print(f'错误: 输入目录不存在: {input_dir}')
        return 1
    
    print('步骤1: 读取并合并成绩文件...')
    merger = DataMerger(
        exclude_patterns=exclude_patterns,
        subject_mappings=subject_mappings,
        raise_on_conflict=not args.no_conflict_error,
        treat_missing_as_zero=treat_missing_as_zero
    )
    
    try:
        merged_df, merge_info = merger.process_folder(input_dir, match_by=match_by)
    except Exception as e:
        print(f'错误: 合并失败 - {e}')
        return 1
    
    subjects = merge_info['subjects']
    print(f'  成功处理 {merge_info["total_files"]} 个文件')
    print(f'  识别科目: {subjects}')
    print(f'  匹配学生: {merge_info["matched_students"]} 人')
    print()
    
    if args.verbose and 'verification_reports' in merge_info:
        print('=' * 70)
        print('列名识别详情报告')
        print('=' * 70)
        for report in merge_info['verification_reports']:
            print('\n' + report + '\n')
    
    if merge_info['unmatched_students']:
        print('  警告: 部分学生存在未匹配记录:')
        for item in merge_info['unmatched_students']:
            print(f'    {item["subject"]}: {len(item["missing_students"])} 人缺失')
        print()
    
    print('步骤2: 计算加权总评成绩...')
    calculator = ScoreCalculator(
        subject_weights=subject_weights, 
        component_weights=component_weights,
        treat_missing_as_zero=treat_missing_as_zero
    )
    
    result_df, calc_stats = calculator.process_merged_data(
        merged_df, subjects, calculate_overall=True
    )
    
    print(f'  成绩构成权重: {component_weights}')
    for sub_stat in calc_stats['subject_totals']:
        mean_str = f'{sub_stat["mean"]}' if sub_stat["mean"] is not None else '(全部为空)'
        print(f'  {sub_stat["subject"]}: 平均分 {mean_str}')
    
    if calc_stats['warnings']:
        print()
        print('  【警告】:')
        for warning in calc_stats['warnings']:
            print(f'    ⚠️  {warning["message"]}')
        print()
    
    if calc_stats['overall_stats']:
        print(f'  综合总评: 平均分 {calc_stats["overall_stats"]["mean"]}')
    print()
    
    print('步骤3: 保存成绩汇总表...')
    output_path = output_prefix + '_成绩汇总.xlsx'
    merger.save_merged_data(result_df, output_path)
    print(f'  已保存: {output_path}')
    print()
    
    print('步骤4: 生成分数段统计和预警...')
    analyzer = ScoreAnalyzer(fail_threshold=fail_threshold)
    
    total_columns = [f'{s}_总评成绩' for s in subjects]
    if '综合总评' in result_df.columns:
        total_columns.append('综合总评')
    
    analysis_result = analyzer.analyze_all_scores(result_df, total_columns)
    fail_students_df = analyzer.get_fail_students(result_df, total_columns)
    
    report_text = analyzer.generate_report_text(analysis_result, fail_students_df)
    print(report_text)
    print()
    
    print('步骤5: 保存分析报告...')
    text_path, excel_path = analyzer.save_report(
        analysis_result, fail_students_df, output_prefix, report_text
    )
    
    print(f'  文本报告: {text_path}')
    if len(fail_students_df) > 0:
        print(f'  预警Excel: {excel_path}')
    print()
    
    print('=' * 70)
    print('处理完成!')
    print('=' * 70)
    print()
    print('输出文件清单:')
    print(f'  1. {os.path.basename(output_path)} - 完整成绩汇总表')
    print(f'  2. {os.path.basename(text_path)} - 详细分析报告')
    if len(fail_students_df) > 0:
        print(f'  3. {os.path.basename(excel_path)} - 不及格预警名单')
    
    return 0


def run_verify(args):
    print('=' * 70)
    print('验证模式（生成测试数据并自动验证）')
    print('=' * 70)
    print()
    
    output_dir = args.output
    student_count = args.count
    fail_threshold = args.fail_threshold
    component_weights = parse_weights_config(args.component_weights)
    
    print(f'参数配置:')
    print(f'  输出目录: {output_dir}')
    print(f'  学生数量: {student_count}')
    print(f'  成绩构成权重: {component_weights}')
    print(f'  缺考按0分计算: 是（默认行为）')
    print()
    
    os.makedirs(output_dir, exist_ok=True)
    
    verify_subdir = os.path.join(output_dir, '_验证基准')
    os.makedirs(verify_subdir, exist_ok=True)
    
    print('步骤1: 生成验证基准数据...')
    base_df = generate_verification_report(verify_subdir, student_count, component_weights)
    print(f'  已生成 {len(base_df)} 条学生记录')
    print(f'  保存到: {verify_subdir}/')
    print()
    
    print('步骤2: 验证每种列名变体的识别结果...')
    print('-' * 70)
    
    detector = ColumnDetector()
    all_variations = COLUMN_NAME_VARIATIONS
    
    verification_summary = []
    all_passed = True
    
    for col_type in COLUMN_TYPE_ORDER:
        if col_type not in all_variations:
            continue
        
        variations = all_variations[col_type]
        print(f'\n【{col_type}】列名变体测试:')
        
        for variant in variations:
            result = detector.detect_column_type(variant)
            
            if result and result[0] == col_type:
                status = '✓ 通过'
                match_level = result[1]
                level_desc = {
                    'exact': '精确匹配',
                    'prefix': '前缀匹配',
                    'regex': '正则匹配'
                }.get(match_level, match_level)
                print(f'    {variant:25} -> {status} ({level_desc})')
                verification_summary.append({
                    'type': col_type,
                    'variant': variant,
                    'passed': True,
                    'match_level': match_level
                })
            else:
                status = '✗ 失败'
                all_passed = False
                if result:
                    actual = result[0]
                    print(f'    {variant:25} -> {status} (错误识别为: {actual})')
                else:
                    print(f'    {variant:25} -> {status} (未识别)')
                verification_summary.append({
                    'type': col_type,
                    'variant': variant,
                    'passed': False,
                    'actual': result[0] if result else None
                })
    
    print()
    print('-' * 70)
    print('列名变体验证摘要:')
    print('-' * 70)
    
    passed_count = sum(1 for s in verification_summary if s['passed'])
    total_count = len(verification_summary)
    print(f'  总测试数: {total_count}')
    print(f'  通过: {passed_count}')
    print(f'  失败: {total_count - passed_count}')
    
    if not all_passed:
        print(f'\n  失败的变体:')
        for s in verification_summary:
            if not s['passed']:
                actual = s.get('actual', '未识别')
                print(f'    {s["type"]}: {s["variant"]} -> {actual}')
    print()
    
    print('步骤3: 生成各科成绩表（完整数据 + 缺考数据）...')
    subjects = ['语文', '数学', '英语', '物理', '化学']
    from data_generator import create_varied_columns
    
    test_files = []
    missing_cases = []
    
    for i, subject in enumerate(subjects):
        temp_df = base_df[['student_id', 'student_name', '平时成绩', '期中成绩', '期末成绩']].copy()
        temp_df = create_varied_columns(temp_df, variation_seed=i)
        
        temp_detector = ColumnDetector()
        temp_analysis = temp_detector.analyze_column_matches(list(temp_df.columns))
        
        col_mapping = {}
        for col_type, summary in temp_analysis['match_summary'].items():
            col_mapping[col_type] = summary['selected']
        
        score_columns = {
            '平时成绩': col_mapping.get('平时成绩'),
            '期中成绩': col_mapping.get('期中成绩'),
            '期末成绩': col_mapping.get('期末成绩')
        }
        
        if i < 2:
            score_types = ['平时成绩', '期中成绩', '期末成绩']
            target_score_type = score_types[i % 3]
            target_col_name = score_columns[target_score_type]
            
            num_missing = max(1, student_count // 5)
            missing_indices = base_df.sample(n=num_missing, random_state=i).index
            
            for idx in missing_indices:
                temp_df.loc[idx, target_col_name] = None
                
                student_id = base_df.loc[idx, 'student_id']
                student_name = base_df.loc[idx, 'student_name']
                original_score = base_df.loc[idx, target_score_type]
                
                expected_total = 0.0
                for score_type in score_types:
                    if score_type == target_score_type:
                        expected_total += 0 * component_weights.get(score_type, 0.3)
                    else:
                        expected_total += base_df.loc[idx, score_type] * component_weights.get(score_type, 0.3)
                
                missing_cases.append({
                    'subject': subject,
                    'student_id': student_id,
                    'student_name': student_name,
                    'missing_column_type': target_score_type,
                    'missing_column_name': target_col_name,
                    'original_score': original_score,
                    'expected_total': round(expected_total, 2)
                })
        
        filename = f'{subject}成绩表.xlsx'
        filepath = os.path.join(output_dir, filename)
        temp_df.to_excel(filepath, index=False, engine='openpyxl')
        test_files.append((subject, filepath))
        
        cols = list(temp_df.columns)
        print(f'  {subject}: 列名 = {cols}')
        if i < 2:
            print(f'    注入 {num_missing} 条缺考数据')
    
    print()
    
    print('步骤4: 自动识别列并合并文件（排除验证基准数据）...')
    merger = DataMerger(
        exclude_patterns=['_验证基准', '验证基准数据', '_verify'],
        raise_on_conflict=True,
        treat_missing_as_zero=True
    )
    
    merged_df, merge_info = merger.process_folder(output_dir)
    
    print(f'  识别科目: {merge_info["subjects"]}')
    print(f'  匹配学生: {merge_info["matched_students"]} 人')
    print()
    
    print('步骤5: 计算加权总评（缺考按0分）...')
    calculator = ScoreCalculator(
        component_weights=component_weights,
        treat_missing_as_zero=True
    )
    result_df, _ = calculator.process_merged_data(merged_df, subjects)
    print()
    
    print('步骤6: 验证完整数据计算准确性...')
    verify_passed = True
    discrepancies = []
    
    for idx in base_df.index:
        student_id = base_df.loc[idx, 'student_id']
        expected_total = base_df.loc[idx, '总评成绩']
        
        for subject in subjects:
            col_name = f'{subject}_总评成绩'
            if col_name in result_df.columns:
                result_mask = result_df['student_id'].astype(str).str.strip() == str(student_id).strip()
                if result_mask.any():
                    actual_total = result_df.loc[result_mask.idxmax(), col_name]
                    
                    is_missing_case = False
                    for case in missing_cases:
                        if case['student_id'] == student_id and case['subject'] == subject:
                            is_missing_case = True
                            expected_total_for_missing = case['expected_total']
                            if pd.isna(actual_total) or abs(actual_total - expected_total_for_missing) > 0.01:
                                verify_passed = False
                                discrepancies.append({
                                    'student': student_id,
                                    'subject': subject,
                                    'type': '缺考数据',
                                    'expected': expected_total_for_missing,
                                    'actual': actual_total
                                })
                            break
                    
                    if not is_missing_case:
                        if pd.isna(actual_total) or abs(actual_total - expected_total) > 0.01:
                            verify_passed = False
                            discrepancies.append({
                                'student': student_id,
                                'subject': subject,
                                'type': '完整数据',
                                'expected': expected_total,
                                'actual': actual_total
                            })
    
    print(f'  基准总评计算: 平时{component_weights.get("平时成绩", 0.3)} + '
          f'期中{component_weights.get("期中成绩", 0.3)} + '
          f'期末{component_weights.get("期末成绩", 0.4)}')
    print(f'  缺考处理: 缺考成绩按0分计算，权重保留')
    
    if verify_passed:
        print(f'  验证结果: 通过')
        print(f'  所有 {len(base_df)} 名学生的加权计算均与基准一致')
        if missing_cases:
            print(f'  缺考数据验证: {len(missing_cases)} 条缺考记录全部正确按0分计算')
    else:
        print(f'  验证结果: 失败')
        print(f'  发现 {len(discrepancies)} 处差异:')
        for d in discrepancies[:15]:
            print(f'    学号 {d["student"]} {d["subject"]} ({d["type"]}): 预期 {d["expected"]}, 实际 {d["actual"]}')
        if len(discrepancies) > 15:
            print(f'    ... 还有 {len(discrepancies) - 15} 处')
    print()
    
    print('步骤7: 执行完整分析...')
    analyzer = ScoreAnalyzer(fail_threshold=fail_threshold)
    
    total_columns = [f'{s}_总评成绩' for s in subjects]
    if '综合总评' in result_df.columns:
        total_columns.append('综合总评')
    
    analysis_result = analyzer.analyze_all_scores(result_df, total_columns)
    fail_students_df = analyzer.get_fail_students(result_df, total_columns)
    
    report_text = analyzer.generate_report_text(analysis_result, fail_students_df)
    
    output_prefix = os.path.join(output_dir, '验证结果')
    text_path, excel_path = analyzer.save_report(
        analysis_result, fail_students_df, output_prefix, report_text
    )
    
    merged_output = output_prefix + '_成绩汇总.xlsx'
    merger.save_merged_data(result_df, merged_output)
    
    print(f'  已保存验证结果到: {output_dir}/')
    print()
    
    print('=' * 70)
    print('验证完成!')
    print('=' * 70)
    print()
    print('验证摘要:')
    print(f'  列名变体验证: {passed_count}/{total_count} 通过')
    print(f'  完整数据计算: {"通过" if verify_passed and not any(d["type"] == "完整数据" for d in discrepancies) else "失败"}')
    if missing_cases:
        print(f'  缺考数据计算: {"通过" if verify_passed and not any(d["type"] == "缺考数据" for d in discrepancies) else "失败"}')
    print()
    
    overall_passed = all_passed and verify_passed
    return 0 if overall_passed else 1


def main():
    parser = argparse.ArgumentParser(
        description='教师成绩处理工具 - 自动合并多科成绩、计算加权总评、生成统计分析',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例用法:
  # 生成模拟成绩数据（带随机列名变体，用于测试）
  python grade_tool.py generate -o ./test_data -n 30 --verify
  
  # 处理实际成绩文件（缺考默认按0分计算）
  python grade_tool.py process -i ./scores -o ./output/期末成绩
  
  # 使用自定义权重，显示详细列名识别报告
  python grade_tool.py process -i ./scores -o ./output \
    --component-weights "平时成绩:0.4,期中成绩:0.2,期末成绩:0.4" \
    -v
  
  # 缺考忽略不参与计算（改回旧行为）
  python grade_tool.py process -i ./scores -o ./output \
    --no-missing-as-zero
  
  # 手动指定科目名映射，排除特定文件
  python grade_tool.py process -i ./scores -o ./output \
    --subject-map "老师A提交.xlsx:语文,老师B.xlsx:数学" \
    --exclude "草稿" "备份"
  
  # 完整验证模式（测试所有列名变体和计算准确性）
  python grade_tool.py verify -o ./verify_test -n 50
        '''
    )
    
    subparsers = parser.add_subparsers(dest='command', help='可用命令')
    
    generate_parser = subparsers.add_parser('generate', help='生成模拟成绩表')
    generate_parser.add_argument('-o', '--output', required=True, help='输出目录')
    generate_parser.add_argument('-n', '--count', type=int, default=30, help='学生数量 (默认: 30)')
    generate_parser.add_argument('-s', '--subjects', nargs='+', 
                                default=['语文', '数学', '英语', '物理', '化学'],
                                help='科目列表 (默认: 语文 数学 英语 物理 化学)')
    generate_parser.add_argument('--no-vary', action='store_true', 
                                help='不随机列名（所有表使用相同列名）')
    generate_parser.add_argument('--verify', action='store_true', 
                                help='同时生成验证基准数据（含预期总评，保存到子目录）')
    generate_parser.set_defaults(func=run_generate)
    
    process_parser = subparsers.add_parser('process', help='处理成绩文件（合并+计算+分析）')
    process_parser.add_argument('-i', '--input', required=True, help='包含成绩文件的输入目录')
    process_parser.add_argument('-o', '--output', required=True, help='输出文件前缀（不含扩展名）')
    process_parser.add_argument('--match-by', default='auto', 
                               choices=['auto', 'student_id', 'student_name'],
                               help='学生匹配键 (默认: auto 自动选择)')
    process_parser.add_argument('--fail-threshold', type=int, default=60, 
                               help='不及格阈值 (默认: 60)')
    process_parser.add_argument('--component-weights', type=str, 
                               default='平时成绩:0.3,期中成绩:0.3,期末成绩:0.4',
                               help='成绩构成权重，格式: "平时成绩:0.3,期中成绩:0.3,期末成绩:0.4"')
    process_parser.add_argument('--subject-weights', type=str, default=None,
                               help='科目权重，格式: "语文:1.0,数学:1.5,英语:1.0"')
    process_parser.add_argument('--exclude', nargs='+', default=None,
                               help='要排除的文件名模式（如 "验证基准" "草稿"）')
    process_parser.add_argument('--subject-map', type=str, default=None,
                               help='科目名映射，格式: "文件A.xlsx:语文,文件B:数学"')
    process_parser.add_argument('--no-missing-as-zero', action='store_true',
                               help='缺考成绩忽略不参与计算（默认是按0分计算）')
    process_parser.add_argument('--no-conflict-error', action='store_true',
                               help='列名冲突时不报错，改为警告（如两个平时成绩列）')
    process_parser.add_argument('-v', '--verbose', action='store_true',
                               help='显示详细的列名识别报告')
    process_parser.set_defaults(func=run_process)
    
    verify_parser = subparsers.add_parser('verify', help='验证模式（全面测试列名识别和计算准确性）')
    verify_parser.add_argument('-o', '--output', required=True, help='输出目录')
    verify_parser.add_argument('-n', '--count', type=int, default=30, help='学生数量 (默认: 30)')
    verify_parser.add_argument('--fail-threshold', type=int, default=60, help='不及格阈值 (默认: 60)')
    verify_parser.add_argument('--component-weights', type=str, 
                               default='平时成绩:0.3,期中成绩:0.3,期末成绩:0.4',
                               help='成绩构成权重')
    verify_parser.set_defaults(func=run_verify)
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return 0
    
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
