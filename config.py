DEFAULT_WEIGHTS = {
    '平时成绩': 0.3,
    '期中成绩': 0.3,
    '期末成绩': 0.4
}

COLUMN_PATTERNS = {
    '平时成绩': {
        'exact': ['平时成绩', '平时分', '日常成绩', '作业成绩', '平时表现',
                  'UsualScore', 'DailyScore', 'HomeworkScore'],
        'prefix': ['平时'],
        'regex': ['^usual$', '^daily$', '^homework$', '平时.*成绩', '平时.*分']
    },
    '期中成绩': {
        'exact': ['期中成绩', '期中考', '期中考试', '期中测评',
                  'Midterm', 'MidtermExam', 'MidtermScore'],
        'prefix': ['期中'],
        'regex': ['期中.*成绩', '期中.*考']
    },
    '期末成绩': {
        'exact': ['期末成绩', '期末考', '期末考试', '期末测评',
                  'Final', 'FinalExam', 'FinalScore'],
        'prefix': ['期末'],
        'regex': ['期末.*成绩', '期末.*考']
    },
    '总评成绩': {
        'exact': ['总评成绩', '总成绩', '总分', 'Overall'],
        'prefix': ['总评'],
        'regex': ['^overall$', '总评.*成绩']
    },
    'student_name': {
        'exact': ['姓名', '学生姓名', '名字', '学生名字',
                  'Name', 'StudentName', 'StuName', 'student_name'],
        'prefix': ['姓名', '学生姓名', '学生名字'],
        'regex': ['^name$', '^studentname$', '^stuname$', '姓名.*', '学生.*姓名', '学生.*名字']
    },
    'student_id': {
        'exact': ['学号', '学生号', '编号', '序号', '学生编号',
                  'ID', 'StudentID', 'StuID', 'student_id'],
        'prefix': ['学号', '学生号'],
        'regex': ['^id$', '^studentid$', '^stuid$', '学号.*', '学生.*号']
    }
}

COLUMN_TYPE_ORDER = ['student_name', 'student_id', '总评成绩', '平时成绩', '期中成绩', '期末成绩']

SCORE_RANGES = [
    (0, 59, '不及格 (<60)'),
    (60, 69, '及格 (60-69)'),
    (70, 79, '中等 (70-79)'),
    (80, 89, '良好 (80-89)'),
    (90, 100, '优秀 (90-100)')
]

FAIL_THRESHOLD = 60
