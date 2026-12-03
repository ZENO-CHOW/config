import os
import argparse
import shutil
from distutils.core import setup
from Cython.Build import cythonize
from distutils.extension import Extension

# wibuixap.h 所在目录（复制到脚本同目录后这样写即可）
WIBU_INCLUDE_DIR = os.path.dirname(os.path.abspath(__file__))

GAP_C_CONTENT = '#include <wibuixap.h>\nWIBU_PHDR_GAP;\n'


def write_gap_c_file(build_temp, module_name):
    """为每个模块生成一个独立的 gap C 文件（避免并行编译时目标文件冲突）"""
    safe_name = module_name.replace('.', '_').replace(os.sep, '_')
    gap_path = os.path.join(build_temp, f'wibu_gap_{safe_name}.c')
    with open(gap_path, 'w') as f:
        f.write(GAP_C_CONTENT)
    return gap_path


def should_exclude_dir(dir_name, exclude_list):
    """
    Determine if a directory should be excluded based on its name.
    Returns True if the directory name is exactly in the exclude list
    or starts with any name from the exclude list followed by an underscore.
    """
    if dir_name in exclude_list:
        return True
    for ex in exclude_list:
        if dir_name.startswith(ex + '_'):
            return True
    return False


def copy_specific_files(src_dir, dest_dir, extensions, exclude_dirs=None):
    """
    复制指定后缀名的文件到目标目录，排除指定目录

    :param src_dir: 源目录
    :param dest_dir: 目标目录
    :param extensions: 需要复制的文件后缀列表 (如 ['.txt', '.md'])
    :param exclude_dirs: 要排除的目录列表 (如 ['__pycache__', 'tests'])
    """
    if exclude_dirs is None:
        exclude_dirs = []

    for root, dirs, files in os.walk(src_dir):
        # 排除指定目录（就地修改dirs列表以跳过这些目录）
        # Using should_exclude_dir to check for exact matches and prefix+underscore
        dirs[:] = [d for d in dirs if not should_exclude_dir(d, exclude_dirs)]

        for file in files:
            # 仅处理指定后缀的文件
            if not any(file.endswith(ext) for ext in extensions):
                continue

            src_path = os.path.join(root, file)
            # 计算相对路径
            rel_path = os.path.relpath(root, src_dir)
            dest_path = os.path.join(dest_dir, str(rel_path), file) if rel_path != '.' else os.path.join(dest_dir, file)

            # 确保目标目录存在
            os.makedirs(os.path.dirname(dest_path), exist_ok=True)

            # 复制文件
            shutil.copy2(str(src_path), str(dest_path))
            print(f"复制文件: {src_path} -> {dest_path}")


def compile_py_files(src_dir, dest_dir, exclude_init=False, exclude_depth=1, exclude_dirs=None):
    """
    编译源目录中特定层级目录下的.py文件，并复制不需要编译的.py文件

    :param src_dir: 源目录路径
    :param dest_dir: 目标目录路径
    :param exclude_init: 是否排除__init__.py文件
    :param exclude_depth: 编译排除目录深度的py文件（直接复制py文件到目标目录）
    :param exclude_dirs: 要排除的目录列表 (如 ['__pycache__', 'tests'])
    """
    if exclude_dirs is None:
        exclude_dirs = []

    # 检查并创建目标目录
    if not os.path.exists(dest_dir):
        os.makedirs(dest_dir)

    # 准备临时构建目录
    build_temp = os.path.join(dest_dir, 'build_temp')
    if not os.path.exists(build_temp):
        os.makedirs(build_temp)

    # 收集需要编译的二级子目录中的.py文件和需要复制的.py文件
    extensions = []

    for root, dirs, files in os.walk(src_dir):
        # 使用should_exclude_dir检查排除目录
        dirs[:] = [d for d in dirs if not should_exclude_dir(d, exclude_dirs)]

        # 计算当前目录相对于源目录的深度
        rel_path = os.path.relpath(root, src_dir)
        depth = rel_path.count(os.sep) + 1 if rel_path != '.' else 0

        # 跳过根目录（depth=0）
        if depth < exclude_depth:
            # 直接复制根目录和一级子目录中的.py文件
            for file in files:
                if file.endswith('.py'):
                    # 处理排除__init__.py的情况
                    if exclude_init and file == '__init__.py':
                        continue

                    src_path = os.path.join(root, file)
                    dest_path = os.path.join(dest_dir, str(rel_path), file) if rel_path != '.' else os.path.join(
                        dest_dir,
                        file)

                    # 确保目标目录存在
                    os.makedirs(os.path.dirname(dest_path), exist_ok=True)

                    # 复制文件
                    shutil.copy2(str(src_path), str(dest_path))
                    print(f"复制Python文件: {src_path} -> {dest_path}")
            continue

        # 处理二级或更深子目录中的文件
        for file in files:
            if file.endswith('.py'):
                # 处理排除__init__.py的情况
                if exclude_init and file == '__init__.py':
                    continue

                src_path = os.path.join(root, file)

                # 生成模块名：相对路径 + 文件名（不含扩展名）
                mod_rel_path = os.path.relpath(os.path.dirname(src_path), src_dir)
                module_name = os.path.join(mod_rel_path, file[:-3]).replace(os.sep, '.')

                # 创建Extension对象
                gap_c = write_gap_c_file(build_temp, module_name)
                extensions.append(Extension(
                    module_name,
                    [str(src_path), gap_c],
                    include_dirs=[WIBU_INCLUDE_DIR],
                ))

    if not extensions:
        print("未找到需要编译的Python文件")
        return

    # 编译扩展模块
    print(f"开始编译 {len(extensions)} 个文件...")
    script_args = [
        'build_ext',
        '--build-lib', dest_dir,  # 指定编译结果输出目录
        '--build-temp', build_temp,  # 指定临时构建目录
        '-j4'  # 使用4个核心并行编译
    ]

    try:
        # 设置编译参数
        setup(
            ext_modules=cythonize(extensions,
                                  language_level="3",
                                  compiler_directives={"annotation_typing": False},
                                  force=True,),
            script_args=script_args
        )
        print("编译完成！")
    finally:
        # 清理临时目录
        if os.path.exists(build_temp):
            shutil.rmtree(build_temp)


def prompt_user_confirmation(operation_details):
    """
    显示操作详情并要求用户确认

    :param operation_details: 要显示的操作详情信息
    :return: True如果用户确认继续，否则False
    """
    print("\n" + "=" * 50)
    print("即将执行以下操作:")
    print(operation_details)
    print("=" * 50)

    while True:
        response = input("请确认是否继续? [y/n]: ").strip().lower()
        if response in ('y', 'yes'):
            return True
        elif response in ('n', 'no'):
            return False
        else:
            print("无效输入，请输入 y 或 n")


if __name__ == '__main__':
    current_script_path = os.path.abspath(__file__)
    project_root_dir = os.path.dirname(current_script_path)
    project_parent_dir = os.path.dirname(project_root_dir)
    target_dir = os.path.join(project_parent_dir, 'server_release')

    parser = argparse.ArgumentParser(description='编译目录中的Python文件为Cython扩展并复制其他文件')
    parser.add_argument('--src', type=str, help='源目录路径', default=project_root_dir)
    parser.add_argument('--dest', type=str, help='目标目录路径', default=target_dir)
    parser.add_argument('--exclude-init', action='store_true', help='排除__init__.py文件', default='')
    # 添加新参数：要复制的文件后缀和要排除的目录
    parser.add_argument('--copy-exts', nargs='*', help='要复制的文件后缀列表 (例如 .txt .json)',
                        default=['.txt', '.md', '.json', '.env', '.yaml', '.yml', '.pth', '.shx','.TTF', 'docx'])
    parser.add_argument('--exclude-dirs', nargs='*', help='要排除的目录列表 (例如 __pycache__ tests)',
                        default=['__pycache__', 'build', 'train_weights', 'tests', 'dev',
                                 'architecture_funcs','dwf_tools',
                                 ])

    args = parser.parse_args()

    # 构建操作详情信息
    operation_info = (
        f"源目录: {os.path.abspath(args.src)}\n"
        f"目标目录: {os.path.abspath(args.dest)}\n"
        f"排除目录: {args.exclude_dirs}\n"
        f"复制文件类型: {args.copy_exts}\n"
        f"排除__init__.py: {'是' if args.exclude_init else '否'}\n\n"
        "执行操作:\n"
        "1. 编译Python文件为C扩展\n"
        "2. 复制指定的非Python文件\n"
        "警告: 源目录会生成.c文件，建议备份源目录后执行本程序!"
    )

    # 要求用户确认
    if not prompt_user_confirmation(operation_info):
        print("操作已取消")
        exit(0)

    # 执行编译和复制
    compile_py_files(
        src_dir=os.path.abspath(args.src),
        dest_dir=os.path.abspath(args.dest),
        exclude_init=args.exclude_init,
        exclude_dirs=args.exclude_dirs  # 添加排除目录参数
    )

    # 复制指定后缀名的文件到目标目录
    print(f"开始复制指定文件: {args.copy_exts}")
    copy_specific_files(
        os.path.abspath(args.src),
        os.path.abspath(args.dest),
        extensions=args.copy_exts,
        exclude_dirs=args.exclude_dirs
    )

    print("\n所有操作已完成!")