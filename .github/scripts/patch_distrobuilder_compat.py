#!/usr/bin/env python3
"""Support filtered Incus VM filesystem options."""
from pathlib import Path
import sys

BT = chr(96)


def patch_incus_vm(root):
    definition = root / 'shared/definition.go'
    source = definition.read_text()
    marker = 'hosted-filtered-vm-filesystem-options'
    if marker not in source:
        before = '''type DefinitionTargetIncusVM struct {
	Size       uint64 _JSON_NAME_yaml:"size,omitempty"_JSON_NAME_
	BootSize   uint64 _JSON_NAME_yaml:"boot_size,omitempty"_JSON_NAME_
	Filesystem string _JSON_NAME_yaml:"filesystem,omitempty"_JSON_NAME_
}'''.replace('_JSON_NAME_', BT)
        after = '''// hosted-filtered-vm-filesystem-options
type DefinitionTargetIncusVMFilesystemOption struct {
	DefinitionFilter _JSON_NAME_yaml:",inline"_JSON_NAME_
	Options []string _JSON_NAME_yaml:"options,omitempty"_JSON_NAME_
}

type DefinitionTargetIncusVM struct {
	Size uint64 _JSON_NAME_yaml:"size,omitempty"_JSON_NAME_
	BootSize uint64 _JSON_NAME_yaml:"boot_size,omitempty"_JSON_NAME_
	Filesystem string _JSON_NAME_yaml:"filesystem,omitempty"_JSON_NAME_
	FilesystemOptions []DefinitionTargetIncusVMFilesystemOption _JSON_NAME_yaml:"filesystem_options,omitempty"_JSON_NAME_
}'''.replace('_JSON_NAME_', BT)
        if source.count(before) != 1:
            raise ValueError('unexpected Incus VM definition')
        source = source.replace(before, after)
        anchor = 'func (d *Definition) GetEarlyPackages('
        method = '''// GetIncusVMFilesystemOptions returns filtered mkfs arguments for the Incus VM target.
func (d *Definition) GetIncusVMFilesystemOptions(imageTarget ImageTarget) []string {
	var out []string
	for _, option := range d.Targets.Incus.VM.FilesystemOptions {
		if ApplyFilter(&option, d.Image.Release, d.Image.ArchitectureMapped, d.Image.Variant, d.Targets.Type, imageTarget) {
			out = append(out, option.Options...)
		}
	}
	return out
}

'''
        if source.count(anchor) != 1:
            raise ValueError('unexpected Incus definition method location')
        definition.write_text(source.replace(anchor, method + anchor, 1))

    main = root / 'distrobuilder/main_incus.go'
    source = main.read_text()
    before = 'vm, err = newVM(c.global.ctx, imgFile, vmDir, c.global.definition.Targets.Incus.VM.Filesystem, c.global.definition.Targets.Incus.VM.Size, c.global.definition.Targets.Incus.VM.BootSize)'
    after = before[:-1] + ', c.global.definition.GetIncusVMFilesystemOptions(imageTargets))'
    if after not in source:
        if source.count(before) != 1:
            raise ValueError('unexpected Incus VM constructor call')
        main.write_text(source.replace(before, after))

    vm = root / 'distrobuilder/vm.go'
    source = vm.read_text()
    if 'filesystemOptions []string' in source:
        return
    before = '\tbootSize   uint64\n'
    if source.count(before) != 1:
        raise ValueError('unexpected Incus VM fields')
    source = source.replace(before, before + '\tfilesystemOptions []string\n', 1)
    before = 'func newVM(ctx context.Context, imageFile, rootfsDir, fs string, size uint64, bootSize uint64) (*vm, error) {'
    after = 'func newVM(ctx context.Context, imageFile, rootfsDir, fs string, size uint64, bootSize uint64, filesystemOptions []string) (*vm, error) {'
    if source.count(before) != 1:
        raise ValueError('unexpected Incus VM constructor')
    source = source.replace(before, after, 1)
    before = 'return &vm{ctx: ctx, imageFile: imageFile, rootfsDir: rootfsDir, rootFS: fs, size: size, bootSize: bootSize}, nil'
    after = 'return &vm{ctx: ctx, imageFile: imageFile, rootfsDir: rootfsDir, rootFS: fs, size: size, bootSize: bootSize, filesystemOptions: filesystemOptions}, nil'
    if source.count(before) != 1:
        raise ValueError('unexpected Incus VM constructor return')
    source = source.replace(before, after, 1)
    before = 'return shared.RunCommand(v.ctx, nil, nil, "mkfs.ext4", "-F", "-b", "4096", "-i 8192", "-m", "0", "-L", "rootfs", "-E", "resize=536870912", v.getRootfsDevFile())'
    after = '''args := []string{"-F", "-b", "4096", "-i 8192", "-m", "0", "-L", "rootfs", "-E", "resize=536870912"}
		args = append(args, v.filesystemOptions...)
		args = append(args, v.getRootfsDevFile())
		return shared.RunCommand(v.ctx, nil, nil, "mkfs.ext4", args...)'''
    if source.count(before) != 1:
        raise ValueError('unexpected ext4 format command')
    vm.write_text(source.replace(before, after, 1))


if __name__ == '__main__':
    patch_incus_vm(Path(sys.argv[1]))
