import os

models_dir = '/Users/krishna613460gmail.com/Medical Service/medical_app/models'
files = [f for f in os.listdir(models_dir) if f.endswith('.py') and f != '__init__.py']

for fname in files:
    path = os.path.join(models_dir, fname)
    with open(path, 'r') as fh:
        content = fh.read()
    new_content = content.replace('@before_event("Replace", "Save", "Insert")', '@before_event(Replace, Save, Insert)')
    new_content = new_content.replace('@before_event("Replace", "Save")', '@before_event(Replace, Save)')
    if new_content != content:
        with open(path, 'w') as fh:
            fh.write(new_content)
        print('Updated decorators in: ' + fname)
    else:
        print('No decorator changes needed in: ' + fname)

print('Done.')
