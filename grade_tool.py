import os
import sys
import argparse
from typing import Dict, List, Optional

from config import DEFAULT_WEIGHTS
from data_generator import generate_subject_files, generate_verification_report
from data_merger import DataMerger
from score_calculator import ScoreCalculator, parse_weights_config
from score_analyzer import ScoreAnalyzer


def run_generate(args):
    print('=' * 60)
    print('模拟成绩表生成模式')
    print('=' * 60)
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
    
    print('开始生成...')
    files = generate_subject_files(
        output_dir=output_dir,
        student_count=student_count,
        subjects=subjects,
        vary_columns=vary_columns
    )
    
    if generate_verify:
        generate_verification_report(output_dir, student_count, DEFAULT_WEIGHTS)
    
    print()
    print('生成完成!')
    print(f'  共生成 {len(files)} 个成绩文件')
    for subject, path in files.items():
        print(f'    {subject}: {os.path.basename(path)}')
    
    return 0


def run_process(args):
    print('=' * 60)
    print('成绩处理模式')
    print('=' * 60)
    print()
    
    input_dir = args.input
    output_prefix = args.output
    match_by = args.match_by
    fail_threshold = args.fail_threshold
    component_weights = parse_weights_config(args.component_weights)
    subject_weights = parse_weights_config(args.subject_weights) if args.subject_weights else None
    
    print(f'参数配置:')
    print(f'  输入目录: {input_dir}')
    print(f'  输出前缀: {output_prefix}')
    print(f'  匹配键: {match_by}')
    print(f'  不及格阈值: {fail_threshold}分')
    print(f'  成绩构成权重: {component_weights}')
    if subject_weights:
        print(f'  科目权重: {subject_weights}')
    print()
    
    if not os.path.exists(input_dir):
        print(f'错误: 输入目录不存在: {input_dir}')
        return 1
    
    print('步骤1: 读取并合并成绩文件...')
    merger = DataMerger()
    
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
    
    if merge_info['unmatched_students']:
        print('  警告: 部分学生存在未匹配记录:')
        for item in merge_info['unmatched_students']:
            print(f'    {item["subject"]}: {len(item["missing_students"])} 人缺失')
        print()
    
    print('步骤2: 计算加权总评成绩...')
    calculator = ScoreCalculator(
        subject_weights=subject_weights,
        component_weights=component_weights
    )
    
    result_df, calc_stats = calculator.process_merged_data(
        merged_df, subjects, calculate_overall=True
    )
    
    print(f'  成绩构成权重: {component_weights}')
    for sub_stat in calc_stats['subject_totals']:
        print(f'  {sub_stat["subject"]}: 平均分 {sub_stat["mean"]}')
    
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
    
    print('=' * 60)
    print('处理完成!')
    print('=' * 60)
    print()
    print('输出文件清单:')
    print(f'  1. {os.path.basename(output_path)} - 完整成绩汇总表')
    print(f'  2. {os.path.basename(text_path)} - 详细分析报告')
    if len(fail_students_df) > 0:
        print(f'  3. {os.path.basename(excel_path)} - 不及格预警名单')
    
    return 0


def run_verify(args):
    print('=' * 60)
    print('验证模式（生成测试数据并自动验证）')
    print('=' * 60)
    print()
    
    output_dir = args.output
    student_count = args.count
    fail_threshold = args.fail_threshold
    component_weights = parse_weights_config(args.component_weights)
    
    print(f'参数配置:')
    print(f'  输出目录: {output_dir}')
    print(f'  学生数量: {student_count}')
    print(f'  成绩构成权重: {component_weights}')
    print()
    
    os.makedirs(output_dir, exist_ok=True)
    
    print('步骤1: 生成验证基准数据...')
    base_df = generate_verification_report(output_dir, student_count, component_weights)
    print(f'  已生成 {len(base_df)} 条学生记录')
    print()
    
    print('步骤2: 生成各科成绩表（使用随机列名变体）...')
    subjects = ['语文', '数学', '英语', '物理', '化学']
    from data_generator import create_varied_columns
    from copy import deepcopy
    
    test_files = []
    for i, subject in enumerate(subjects):
        temp_df = base_df[['student_id', 'student_name', '平时成绩', '期中成绩', '期末成绩']].copy()
        temp_df = create_varied_columns(temp_df, variation_seed=i)
        
        filename = f'{subject}成绩表.xlsx'
        filepath = os.path.join(output_dir, filename)
        temp_df.to_excel(filepath, index=False, engine='openpyxl')
        test_files.append((subject, filepath))
        
        cols = list(temp_df.columns)
        print(f'  {subject}: 列名 = {cols}')
    
    print()
    
    print('步骤3: 自动识别列并合并文件...')
    merger = DataMerger()
    merged_df, merge_info = merger.process_folder(output_dir)
    
    print(f'  识别科目: {merge_info["subjects"]}')
    print(f'  匹配学生: {merge_info["matched_students"]} 人')
    print()
    
    print('步骤4: 计算加权总评...')
    calculator = ScoreCalculator(component_weights=component_weights)
    result_df, _ = calculator.process_merged_data(merged_df, subjects)
    print()
    
    print('步骤5: 验证计算准确性...')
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
                    if abs(actual_total - expected_total) > 0.01:
                        verify_passed = False
                        discrepancies.append({
                            'student': student_id,
                            'subject': subject,
                            'expected': expected_total,
                            'actual': actual_total
                        })
    
    print(f'  基准总评计算: 平时{component_weights.get("平时成绩", 0.3)} + '
          f'期中{component_weights.get("期中成绩", 0.3)} + '
          f'期末{component_weights.get("期末成绩", 0.4)}')
    
    if verify_passed:
        print(f'  验证结果: 通过')
        print(f'  所有 {len(base_df)} 名学生的加权计算均与基准一致')
    else:
        print(f'  验证结果: 失败')
        print(f'  发现 {len(discrepancies)} 处差异:')
        for d in discrepancies[:10]:
            print(f'    学号 {d["student"]} {d["subject"]}: 预期 {d["expected"]}, 实际 {d["actual"]}')
        if len(discrepancies) > 10:
            print(f'    ... 还有 {len(discrepancies) - 10} 处')
    print()
    
    print('步骤6: 执行完整分析...')
    analyzer = ScoreAnalyzer(fail_threshold=fail_threshold)
    
    total_columns = [f'{s}_总评成绩' for s in subjects]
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
    
    print('=' * 60)
    print('验证完成!')
    print('=' * 60)
    
    return 0 if verify_passed else 1


def main():
    parser = argparse.ArgumentParser(
        description='教师成绩处理工具 - 自动合并多科成绩、计算加权总评、生成统计分析',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例用法:
  # 生成模拟成绩数据（带随机列名变体，用于测试）
  python grade_tool.py generate -o ./test_data -n 30 --verify
  
  # 处理实际成绩文件
  python grade_tool.py process -i ./scores -o ./output/期末成绩
  
  # 使用自定义权重
  python grade_tool.py process -i ./scores -o ./output --component-weights "平时成绩:0.4,期中成绩:0.2,期末成绩:0.4"
  
  # 完整验证模式（生成数据并自动验证列识别和计算准确性）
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
                                help='同时生成验证基准数据（含预期总评）')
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
    process_parser.set_defaults(func=run_process)
    
    verify_parser = subparsers.add_parser('verify', help='验证模式（生成数据+自动验证）')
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
