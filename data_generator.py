import pandas as pd
import random
import os
from typing import List, Dict, Optional

CHINESE_SURNAMES = ['王', '李', '张', '刘', '陈', '杨', '黄', '赵', '周', '吴',
                    '徐', '孙', '胡', '朱', '高', '林', '何', '郭', '马', '罗',
                    '梁', '宋', '郑', '谢', '韩', '唐', '冯', '于', '董', '萧']
CHINESE_GIVEN_NAMES = ['伟', '芳', '娜', '秀英', '敏', '静', '丽', '强', '磊', '军',
                        '洋', '勇', '艳', '杰', '娟', '涛', '明', '超', '秀兰', '霞',
                        '平', '刚', '桂英', '文', '华', '玲', '辉', '建', '秀珍', '云']

COLUMN_NAME_VARIATIONS = {
    'student_id': [
        '学号', '学生号', '编号', '序号', '学生编号', 'ID', 'StudentID', 'StuID'
    ],
    'student_name': [
        '姓名', '学生姓名', '名字', '学生名字', 'Name', 'StudentName', 'StuName'
    ],
    '平时成绩': [
        '平时成绩', '平时', '平时分', '日常成绩', '作业成绩', '平时表现',
        'UsualScore', 'DailyScore', 'HomeworkScore'
    ],
    '期中成绩': [
        '期中成绩', '期中', '期中考', '期中考试', '期中测评',
        'Midterm', 'MidtermScore', 'MidtermExam'
    ],
    '期末成绩': [
        '期末成绩', '期末', '期末考', '期末考试', '期末测评',
        'Final', 'FinalScore', 'FinalExam'
    ]
}


def generate_student_names(count: int) -> List[str]:
    names = []
    while len(names) < count:
        surname = random.choice(CHINESE_SURNAMES)
        given_name = random.choice(CHINESE_GIVEN_NAMES)
        if random.random() < 0.5:
            given_name += random.choice(CHINESE_GIVEN_NAMES)
        full_name = surname + given_name
        if full_name not in names:
            names.append(full_name)
    return names


def generate_scores(count: int, min_score: int = 40, max_score: int = 100) -> List[int]:
    scores = []
    for _ in range(count):
        if random.random() < 0.1:
            score = random.randint(min_score, 59)
        elif random.random() < 0.3:
            score = random.randint(60, 79)
        elif random.random() < 0.5:
            score = random.randint(80, 89)
        else:
            score = random.randint(90, max_score)
        scores.append(score)
    return scores


def generate_student_data(student_count: int) -> pd.DataFrame:
    names = generate_student_names(student_count)
    data = {
        'student_id': [f'2024{str(i+1).zfill(4)}' for i in range(student_count)],
        'student_name': names,
        '平时成绩': generate_scores(student_count),
        '期中成绩': generate_scores(student_count),
        '期末成绩': generate_scores(student_count)
    }
    return pd.DataFrame(data)


def create_varied_columns(df: pd.DataFrame, variation_seed: Optional[int] = None) -> pd.DataFrame:
    if variation_seed is not None:
        random.seed(variation_seed)
    
    new_df = df.copy()
    column_mapping = {}
    
    for standard_col in ['student_id', 'student_name', '平时成绩', '期中成绩', '期末成绩']:
        if standard_col in new_df.columns:
            variations = COLUMN_NAME_VARIATIONS.get(standard_col, [standard_col])
            new_col_name = random.choice(variations)
            column_mapping[standard_col] = new_col_name
    
    new_df = new_df.rename(columns=column_mapping)
    return new_df


def generate_subject_files(output_dir: str, student_count: int = 30, 
                           subjects: List[str] = None, 
                           vary_columns: bool = True) -> Dict[str, str]:
    if subjects is None:
        subjects = ['语文', '数学', '英语', '物理', '化学']
    
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    
    base_data = generate_student_data(student_count)
    generated_files = {}
    
    for i, subject in enumerate(subjects):
        if vary_columns:
            df = create_varied_columns(base_data, variation_seed=i)
        else:
            df = base_data.copy()
        
        filename = f'{subject}成绩表.xlsx'
        filepath = os.path.join(output_dir, filename)
        df.to_excel(filepath, index=False, engine='openpyxl')
        generated_files[subject] = filepath
        print(f'  生成: {filename}')
    
    return generated_files


def generate_verification_report(output_dir: str, student_count: int = 30,
                                  weights: Dict[str, float] = None) -> pd.DataFrame:
    if weights is None:
        from config import DEFAULT_WEIGHTS
        weights = DEFAULT_WEIGHTS
    
    df = generate_student_data(student_count)
    
    total_weight = sum(weights.values())
    df['总评成绩'] = 0.0
    for col, weight in weights.items():
        if col in df.columns:
            df['总评成绩'] += df[col] * weight / total_weight
    
    df['总评成绩'] = df['总评成绩'].round(2)
    
    report_path = os.path.join(output_dir, '验证基准数据.xlsx')
    df.to_excel(report_path, index=False, engine='openpyxl')
    print(f'  生成验证基准数据: {report_path}')
    
    return df


def main():
    import argparse
    parser = argparse.ArgumentParser(description='生成模拟成绩表')
    parser.add_argument('-o', '--output', required=True, help='输出目录')
    parser.add_argument('-n', '--count', type=int, default=30, help='学生数量')
    parser.add_argument('-s', '--subjects', nargs='+', default=['语文', '数学', '英语', '物理', '化学'],
                        help='科目列表')
    parser.add_argument('--no-vary', action='store_true', help='不随机列名（所有表使用相同列名）')
    parser.add_argument('--verify', action='store_true', help='生成验证基准数据')
    
    args = parser.parse_args()
    
    print(f'开始生成模拟成绩表...')
    print(f'  输出目录: {args.output}')
    print(f'  学生数量: {args.count}')
    print(f'  科目: {args.subjects}')
    
    files = generate_subject_files(
        output_dir=args.output,
        student_count=args.count,
        subjects=args.subjects,
        vary_columns=not args.no_vary
    )
    
    if args.verify:
        from config import DEFAULT_WEIGHTS
        generate_verification_report(args.output, args.count, DEFAULT_WEIGHTS)
    
    print(f'\n完成！共生成 {len(files)} 个成绩文件。')


if __name__ == '__main__':
    main()
