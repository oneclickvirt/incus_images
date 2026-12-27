package shared

import (
	"reflect"
	"testing"
)

func TestHostedIncusVMFilesystemOptions(t *testing.T) {
	definition := Definition{
		Image: DefinitionImage{Release: "9", ArchitectureMapped: "x86_64", Variant: "default"},
		Targets: DefinitionTarget{Type: DefinitionFilterTypeVM, Incus: DefinitionTargetIncus{
			VM: DefinitionTargetIncusVM{FilesystemOptions: []DefinitionTargetIncusVMFilesystemOption{
				{DefinitionFilter: DefinitionFilter{Releases: []string{"9"}, Architectures: []string{"x86_64"}, Types: []DefinitionFilterType{DefinitionFilterTypeVM}}, Options: []string{"-O", "^metadata_csum_seed,^orphan_file"}},
				{DefinitionFilter: DefinitionFilter{Releases: []string{"8"}}, Options: []string{"-O", "ignored"}},
			}},
		}},
	}
	got := definition.GetIncusVMFilesystemOptions(ImageTargetAll | ImageTargetVM)
	want := []string{"-O", "^metadata_csum_seed,^orphan_file"}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("filesystem options = %#v, want %#v", got, want)
	}
}
