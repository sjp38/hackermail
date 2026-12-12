# SPDX-License-Identifier: GPL-2.0

import os
import subprocess
import sys

import _hkml
import hkml_patch

def add_patch_recipients(patch_file, to, cc):
    mail = _hkml.read_mbox_file(patch_file)[0]
    patch = hkml_patch.Patch(mail)
    patch.add_recipients(to, cc)
    to_write, err = patch.format_str()
    if err is not None:
        return err

    with open(patch_file, 'w') as f:
        f.write(to_write)

def do_todo(patch_file):
    with open(patch_file) as f:
        content = f.read()
    three_dash_slices = content.split('\n---\n')
    if len(three_dash_slices) < 2:
        return
    pars = three_dash_slices[0].split('\n\n')
    par_idxs_for_commentary = []
    pars_for_commentary = []
    for idx, par in enumerate(pars):
        if par.split('\n')[0] == '/* TODO: move below to commentary */':
            # move all paragraphs except the alst one (tags including S-o-b)
            print()
            print('Found TODO for moving below paragraphs to commentary.')
            print()
            print('\n\n'.join(pars[idx:-1]))
            print()
            answer = input('Do that? [Y/n] ')
            if answer.lower() == 'n':
                print('Fine, I will not do that')
                continue
            for i in range(idx, len(pars) - 1):
                par_idxs_for_commentary.append(i)
                par = pars[i]
                if i == idx:
                    par = '\n'.join(par.split('\n')[1:])
                pars_for_commentary.append(par)
            break

        if par.startswith('TODO: move to commentary\n'):
            print()
            print('Found below TODO')
            print()
            print(par)
            print()
            answer = input('Do that? [Y/n] ')
            if answer.lower() == 'n':
                print('Ok, I will not do that')
                continue
            par_idxs_for_commentary.append(idx)
            pars_for_commentary.append('\n'.join(par.split('\n')[1:]))
    if len(par_idxs_for_commentary) == 0:
        return
    commentary = '---\n%s' % '\n\n'.join(pars_for_commentary)
    new_pars = []
    for idx, par in enumerate(pars):
        if idx in par_idxs_for_commentary:
            continue
        new_pars.append(par)
    content = '%s\n%s\n\n%s' % (
            '\n\n'.join(new_pars), commentary,
            '\n---\n'.join(three_dash_slices[1:]))
    with open(patch_file, 'w') as f:
        f.write(content)

def is_linux_tree(dir):
    try:
        # 1da177e4c3f41524e886b7f1b8a0c1fc7321cac2 is the initial commit of
        # Linux' git-era.
        output = subprocess.check_output(
                ['git', '-C', dir, 'log', '--pretty=%s',
                 '1da177e4c3f41524e886b7f1b8a0c1fc7321cac2'],
                stderr=subprocess.DEVNULL).decode()
    except:
        return False
    return output.strip() == 'Linux-2.6.12-rc2'

def is_kunit_patch(patch_file):
    # kunit maintainers willing to be Cc-ed for any kunit tests.  But kunit
    # tests are spread over tree, and therefore MAINTAINERS file cannot handle
    # it always.  Add some additional rules here.

    # damon kunit tests are at mm/damon/tests/
    if 'mm/damon/tests' in patch_file:
        return True
    # most kunit test files are assumed to be named with kunit suffix.
    if 'kunit' in patch_file:
        return True
    return False

def linux_maintainers_of(patch_or_source_file):
    cmd = ['./scripts/get_maintainer.pl', '--nogit', '--nogit-fallback',
           '--norolestats', patch_or_source_file]
    try:
        recipients = subprocess.check_output(cmd).decode().strip().split('\n')
    except Exception as e:
        return None, '%s fail (%s)' % (' '.join(cmd), e)

    return [r for r in recipients if r != ''], None

def find_linux_patch_recipients(patch_file):
    if not os.path.exists('./scripts/get_maintainer.pl'):
        return [], None
    recipients, err = linux_maintainers_of(patch_file)
    if err is not None:
        return [], err
    if is_kunit_patch(patch_file):
        recipients += ['Brendan Higgins <brendan.higgins@linux.dev>',
               'David Gow <davidgow@davidgow.net>',
               'kunit-dev@googlegroups.com',
               'linux-kselftest@vger.kernel.org']
    return recipients, None

def handle_special_recipients(recipients):
    handled = []
    for r in recipients:
        if os.path.exists(r):
            maintainers, err = linux_maintainers_of(r)
            if err is None:
                handled += maintainers
            else:
                return None, err
        else:
            handled.append(r)
    return handled, None

def get_patch_tag_cc(patch_file):
    cc_list = []
    with open(patch_file, 'r') as f:
        txt = f.read()
    pars = txt.split('---')
    if len(pars) < 2:
        return cc_list
    tags_par = pars[0].split('\n\n')[-1]
    for line in tags_par.split('\n'):
        if line.startswith('Cc: '):
            fields = line.split()
            if fields[1] in [
                    '<stable@vger.kernel.org>', '<stable@kernel.org>',
                    'stable@vger.kernel.org', 'stable@kernel.org']:
                recipient = fields[1]
            else:
                recipient = ' '.join(fields[1:])
            cc_list.append(recipient)
    return cc_list

def add_patches_recipients(patch_files, to, cc, first_patch_is_cv,
                           on_linux_tree):
    to, err = handle_special_recipients(to)
    if err is not None:
        return err
    cc, err = handle_special_recipients(cc)
    if err is not None:
        return err
    if on_linux_tree and os.path.exists('./scripts/get_maintainer.pl'):
        print('get_maintainer.pl found.  add recipients using it.')

    total_cc = [] + cc
    cc_for_patches = {}
    for idx, patch_file in enumerate(patch_files):
        if first_patch_is_cv and idx == 0:
            continue
        if on_linux_tree:
            linux_cc, err = find_linux_patch_recipients(patch_file)
            if err is not None:
                return err
            total_cc += linux_cc
        else:
            linux_cc = []
        patch_tag_cc = get_patch_tag_cc(patch_file)
        total_cc += patch_tag_cc
        patch_cc = sorted(list(set(cc + linux_cc + patch_tag_cc)))
        cc_for_patches[patch_file] = patch_cc
    if first_patch_is_cv:
        total_cc = sorted(list(set(total_cc)))
        cc_for_patches[patch_files[0]] = total_cc

    if len(to) == 0 and len(total_cc) > 0:
        print('\nYou did not set --to, and we will set below as Cc:')
        for idx, recipient in enumerate(total_cc):
            print('%d. %s' % (idx, recipient))
        answer = input(
                'Shall I set one of above as To: for all mails? [N/index/q] ')
        if answer == 'q':
            return 'user request quit'
        try:
            to = [total_cc[int(answer)]]
        except:
            to = []
    for patch_file in patch_files:
        patch_cc = cc_for_patches[patch_file]
        for t in to:
            if t in patch_cc:
                patch_cc.remove(t)
        err = add_patch_recipients(patch_file, to, patch_cc)
        if err is not None:
            return 'adding recipients fail (%s)' % err

def fillup_cv(patch_file, subject, content):
    print('I will do below to the coverletter (%s)' % patch_file)
    print('- replace "*** SUBJECT HERE ***" with')
    print()
    print('    %s' % subject)
    print()
    print('- replace "*** BLURB HERE ***" with')
    content_lines = content.split('\n')
    preview_lines = []
    if len(content_lines) > 5:
        preview_lines += content_lines[:2]
        preview_lines.append('[...]')
        preview_lines += content_lines[-2:]
    else:
        preview_lines = content_lines
    print()
    for l in preview_lines:
        print('    %s' % l)
    print()
    answer = input('looks good? [Y/n] ')
    if answer.lower() == 'n':
        print('ok, I will keep it (%s) untouched' % patch_file)
        return

    with open(patch_file, 'r') as f:
        cv_orig_content = f.read()
    cv_content = cv_orig_content.replace('*** SUBJECT HERE ***', subject)
    cv_content = cv_content.replace('*** BLURB HERE ***', content)
    with open(patch_file, 'w') as f:
        f.write(cv_content)

def fillup_cv_from_commit(patch_file, commit):
    cv_content = subprocess.check_output(
            ['git', 'log', '-1', '--pretty=%b', commit]).decode().strip()
    # paragraphs
    cv_pars = cv_content.split('\n\n')
    if len(cv_pars) < 2:
        print('Less than two paragraphs.  Forgiving coverletter update.')
        return

    subject = cv_pars[0]
    body_pars = cv_pars[1:]
    for line in body_pars[-1].split('\n'):
        if line.startswith('Signed-off-by:'):
            body_pars = body_pars[:-1]
            break
    content = '\n\n'.join(body_pars)

    fillup_cv(patch_file, subject, content)

def find_topic_merge_commit(base_commit, last_commit):
    hashes_lines = subprocess.check_output(
            ['git', 'log', '-900', '--pretty=%H %P']
            ).decode().strip().split('\n')
    for hashes in [l.split() for l in hashes_lines]:
        if len(hashes) != 3:
            continue
        if hashes[1] != base_commit or hashes[2] != last_commit:
            continue
        return hashes[0]
    return None

def update_baseline_to_parent(patch_file):
    with open(patch_file, 'r') as f:
        content = f.read()
    lines = content.split('\n')
    base_commit_line = lines[-4]
    if not base_commit_line.startswith('base-commit: '):
        raise Exception('base-commit line not found')
    base_commit = base_commit_line.split()[-1]
    base_commit = subprocess.check_output(
            ['git', 'rev-parse', '%s^' % base_commit]).decode().strip()
    lines[-4] = 'base-commit: %s' % base_commit
    content = '\n'.join(lines)
    with open(patch_file, 'w') as f:
        f.write(content)

def add_base_or_merge_commit_as_cv(patch_file, base_commit, commit_ids):
    merge_commit = find_topic_merge_commit(base_commit, commit_ids[0])
    if merge_commit is None:
        answer = input(
                '\nMay I add the base commit to the coverletter? [Y/n] ')
        if answer.lower() == 'n':
            return

        fillup_cv_from_commit(patch_file, base_commit)
        update_baseline_to_parent(patch_file)
        return

    base_commit_title = subprocess.check_output(
            ['git', 'log', '-1', '--pretty=%s', base_commit]).decode().strip()
    merge_commit_title = subprocess.check_output(
        ['git', 'log', '-1', '--pretty=%s', merge_commit]).decode().strip()

    print('\nMay I add below as the coverletter?')
    print()
    print('1. Message of the baseline commit (%s) # default' % base_commit_title)
    print('2. Message of the merge commit (%s)' % merge_commit_title)
    print('3. No, do noting for the coverletter')
    print()
    answer = input('Select: ')
    selections = [base_commit, merge_commit, None]
    try:
        cv_commit = selections[int(answer) - 1]
    except:
        cv_commit = base_commit
    if cv_commit is None:
        return
    fillup_cv_from_commit(patch_file, cv_commit)

def fillup_cv_from_file(patch_file, cv_file):
    with open(cv_file, 'r') as f:
        content = f.read()
    pars = content.split('\n\n')
    subject = pars[0]
    content = '\n\n'.join(pars[1:])

    print("Adding cover letter content from '%s' as you requested." % cv_file)
    fillup_cv(patch_file, subject, content)

def commit_subject_to_id(subject):
    subjects_txt = subprocess.check_output(
            'git log -2000 --pretty=%s'.split()).decode()
    for idx, commit_subject in enumerate(subjects_txt.strip().split('\n')):
        if commit_subject != subject:
            continue
        commit_ids_txt = subprocess.check_output(
                'git log -2000 --pretty=%H'.split()).decode()
        return commit_ids_txt.strip().split('\n')[idx]
    return None

def convert_commits_range_txt(txt):
    idx = txt.find('subject(')
    if idx == -1:
        return txt, len(txt)
    if idx != 0:
        return txt[:idx], idx

    subject_chrs = []
    parentheses_to_close = 1
    for idx, c in enumerate(txt[len('subject('):]):
        if c == '(':
            parentheses_to_close += 1
        elif c == ')':
            parentheses_to_close -= 1
        if parentheses_to_close > 0:
            subject_chrs.append(c)
            continue
        # assume the subject to have balanced parentheses.  If not, this logic
        # fails.
        else:
            break
    processed_len = len('subject(') + idx + 1

    subject = ''.join(subject_chrs)
    commit_id = commit_subject_to_id(subject)
    return commit_id, processed_len

def convert_commit_subjects_to_ids(commits_range_txt):
    '''
    commits_range_txt is 'git'-supporting commits range specification.  For
    easy specification of commits with frequent rebasing, hkml supports having
    'subject(<subject>)' format in the text, to specify a commit of <subject>
    subject.
    '''
    converted_chrs = []
    idx = 0
    while idx < len(commits_range_txt):
        converted_txt, converted_len = convert_commits_range_txt(
                commits_range_txt[idx:])
        if converted_txt is None:
            return None
        converted_chrs.append(converted_txt)
        idx += converted_len
    return ''.join(converted_chrs)

def format_patches(args, on_linux_tree):
    commits_range = convert_commit_subjects_to_ids(args.commits)
    if commits_range is None:
        return None, 'commits range to commit ids parsing fail'
    commit_ids = [hash for hash in subprocess.check_output(
        ['git', 'log', '--pretty=%H', commits_range]
        ).decode().strip().split('\n') if hash != '']
    if len(commit_ids) == 0:
        return None, 'no commit to format patch'
    if len(commit_ids) > 1:
        add_cv = True
    else:
        add_cv = False

    base_commit = subprocess.check_output(
            ['git', 'rev-parse', '%s^' % commit_ids[-1]]).decode().strip()
    cmd = ['git', 'format-patch', commits_range, '--base', base_commit,
           '-o', args.output_dir]
    if add_cv:
        cmd.append('--cover-letter')
    if args.subject_prefix is not None:
        cmd.append('--subject-prefix=%s' % args.subject_prefix)
    elif args.rfc is True:
        cmd.append('--rfc')
    patch_files = subprocess.check_output(cmd).decode().strip().split('\n')
    print('made below patch files')
    print('\n'.join(patch_files))
    print()

    err = add_patches_recipients(patch_files, args.to, args.cc, add_cv,
                                 on_linux_tree)
    if err is not None:
        return None, 'adding recipients fail (%s)' % err

    if add_cv:
        if args.cv is None:
            add_base_or_merge_commit_as_cv(
                    patch_files[0], base_commit, commit_ids)
        else:
            fillup_cv_from_file(patch_files[0], args.cv)

    for patch_file in patch_files:
        do_todo(patch_file)

    return patch_files, None

def notify_abort(patch_files):
    print('Aborting remaining works.')
    print(' '.join([
    'Patches are generated as below.',
    "You can manually modify those or use 'hkml patch format' again."]))
    print()
    for patch_file in patch_files:
        print('    %s' % patch_file)

def ok_to_continue(patch_files):
    answer = input('Looks good? [Y/n] ')
    if answer.lower() != 'n':
        return True
    notify_abort(patch_files)
    return False

def review_patches(on_linux_tree, patch_files):
    '''Return whether to abort remaining works'''
    if on_linux_tree and os.path.exists('./scripts/checkpatch.pl'):
        print('\ncheckpatch.pl found.  shall I run it?')
        print('(hint: you can do this manually via \'hkml patch check\')')
        answer = input('[Y/n/q] ')
        if answer.lower() == 'q':
            return True
        if answer.lower() != 'n':
            hkml_patch.check_patches(
                    './scripts/checkpatch.pl', patch_files, None,
                    rm_patches=False, check_recipients='do')
            if not ok_to_continue(patch_files):
                return True

    print('\nwould you review subjects of formatted patches?')
    answer = input('[Y/n/q] ')
    if answer.lower() == 'q':
        return True
    if answer.lower() != 'n':
        print('below are the subjects')
        for patch_file in patch_files:
            print(_hkml.read_mbox_file(patch_file)[0].subject)
        print()
        if not ok_to_continue(patch_files):
            return True

    print('\nwould you review recipients of formatted patches?')
    print('(hint: you can do this manually via \'hkml patch recipients\')')
    answer = input('[Y/n/q] ')
    if answer.lower() == 'q':
        return True
    if answer.lower() != 'n':
        hkml_patch.list_recipients(patch_files)
    if not ok_to_continue(patch_files):
        return True
    return False

def ensure_intended_abnormal_subject_prefix(subject_prefix, reason):
    print('WARN: --subject_prefix (%s) is not usual: %s' %
          (subject_prefix, reason))
    answer = input('Is this what you really intend? [y/N] ')
    if not answer.lower() == 'y':
        print('Ok, please start again with correct --subject_prefix')
        exit(1)

def is_version_string(txt):
    if not txt.startswith('v'):
        return False
    try:
        float(txt[1:])
        return True
    except:
        pass
    return False

def parse_subject_prefix(subject_prefix):
    # returns invalid reason, whether rfc, version, sequence, and target tree.
    if subject_prefix is None:
        return 'Prefix is none', None, None, None, None

    is_rfc = False
    version = None
    sequence = None
    target_tree = None

    fields = subject_prefix.split()
    if fields[0] == 'RFC':
        fields = fields[1:]
        is_rfc = True
    if fields[0] != 'PATCH':
        return 'First non-RFC field is not "PATCH"', None, None, None, None
    found_target_tree = False
    found_version_nr = False
    found_sequence = False
    for field in fields[1:]:
        if is_version_string(field):
            if found_version_nr:
                return 'More than one version number (%s)' % field, None, \
                        None, None, None
            found_version_nr = True
            version = field
            continue
        seq_field = field.split('/')
        if len(seq_field) == 2 and \
                seq_field[0].isdigit() and seq_field[1].isdigit():
            if found_sequence:
                return 'More than one patch sequence (%s)' % field, None, \
                        None, None, None
            found_sequence = True
            sequence = field
            continue

        if found_target_tree:
            return 'More than one target tree (%s)' % field, None, None, \
                    None, None
        found_target_tree = True
        target_tree = field
    return None, is_rfc, version, sequence, target_tree

def confirm_subject_prefix_intention(
        prefix, is_rfc, version_nr, sequence, target_tree):
    confirm_words = [
            'Accordng to the subject prefix (%s), the patch is ' % prefix]
    if is_rfc:
        confirm_words.append('- for requesting comments (RFC)')
    else:
        confirm_words.append('- not for RFC but to be merged.')
    if version_nr is None:
        confirm_words.append('- the first version')
    else:
        confirm_words.append('- %s version' % version_nr)
    if target_tree:
        confirm_words.append('- target tree %s' % target_tree)
    print('\n'.join(confirm_words))
    answer = input('Is it correct?  Shall I continue? [Y/n] ')
    if answer.lower() == 'n':
        print('Ok, aborting.  Please start again with proper subject prefix')
        exit(1)

def ensure_valid_subject_prefix(subject_prefix):
    invalid_reason, is_rfc, version_nr, sequence, target_tree = \
            parse_subject_prefix(subject_prefix)
    if invalid_reason is not None:
        ensure_intended_abnormal_subject_prefix(subject_prefix, invalid_reason)
        return
    confirm_subject_prefix_intention(
        subject_prefix, is_rfc, version_nr, sequence, target_tree)

def main(args):
    if args.subject_prefix is not None:
        ensure_valid_subject_prefix(args.subject_prefix)
    on_linux_tree = is_linux_tree('./')

    patch_files, err = format_patches(args, on_linux_tree)
    if err is not None:
        print('generating patch files failed (%s)' % err)
        return -1

    abort = review_patches(on_linux_tree, patch_files)
    if abort is True:
        return

    print("\nMay I send the patches?  If you say yes, I will do below")
    print()
    if args.send_in_reply_to is None:
        print('    git send-email \\')
    else:
        print('    git send-email --in-reply-to %s \\' % args.send_in_reply_to)
    for patch_file in patch_files:
        print('            %s \\' % patch_file)
    print()
    print(' '.join([
        'You can manually review and modify the patch files',
        'before answering the next question.']))
    answer = input('Do it? [y/N] ')

    if answer.lower() != 'y':
        return
    answer = input(
            'Add "Message-Id:" header to the patch files after sent? [Y/n] ')
    add_msgid = answer.lower() != 'n'

    print('Ok, I\'m doing "git send-email".  You will still get ' \
            'the prompts from "git send-email" for final confirmation.')
    cmd = ['git', 'send-email', '--confirm', 'always']
    if args.send_in_reply_to:
        cmd += ['--in-reply-to', args.send_in_reply_to]
    cmd += patch_files
    lines = _hkml.cmd_lines_output(cmd)
    msgids = []
    for line in lines:
        fields = line.split()
        if len(fields) == 2 and fields[0].lower() == 'message-id:':
            if len(msgids) > 0 and msgids[-1] == fields[1]:
                continue
            msgids.append(fields[1])
    if len(msgids) != len(patch_files):
        print('collecting message id failed')
        return -1
    print('Patches are sent with below msgids in order:')
    for idx, msgid in enumerate(msgids):
        print('- patch %d: %s' % (idx, msgid))
    print()
    if add_msgid is True:
        for idx, patch_file in enumerate(patch_files):
            with open(patch_file, 'r') as f:
                text = f.read()
            pars = text.split('\n\n')
            pars[0] += '\nMessage-Id: %s' % msgids[idx]
            with open(patch_file, 'w') as f:
                f.write('\n\n'.join(pars))
        print('\'Message-Id:\' headers are also added to patch files.')

def set_argparser(parser):
    parser.add_argument('commits', metavar='<commits>',
                        help='commits to convert to patch files')
    parser.add_argument('-o', '--output_dir', metavar='<dir>', default='./',
                        help='directory to save formatted patch files')
    parser.add_argument('--rfc', action='store_true',
                        help='mark as RFC patches')
    parser.add_argument('--subject_prefix', metavar='<string>',
                        help='subject prefix')
    if sys.version_info >= (3, 7):
        parser.add_argument('--to', metavar='<recipient>', nargs='+',
                            default=[], action='extend',
                            help='To: recipients')
        parser.add_argument('--cc', metavar='<recipient>', nargs='+',
                            default=[], action='extend',
                            help='Cc: recipients')
    else:
        parser.add_argument('--to', metavar='<recipient>', nargs='+',
                            default=[],
                            help='To: recipients')
        parser.add_argument('--cc', metavar='<recipient>', nargs='+',
                            default=[],
                            help='Cc: recipients')
    parser.add_argument('--cv', metavar='<file>',
                        help='file containing cover letter content')
    parser.add_argument('--send_in_reply_to', metavar='<msgid>',
                        help='set --in-reply-to for "git send-email"')
    parser.epilog = ' '.join([
        'If this is called on linux tree and a source file is given to',
        '--to and/or --cc, get_maintainer.pl found maintainers of the file',
        'are added as To and/or Cc, respectively.',
        ])
