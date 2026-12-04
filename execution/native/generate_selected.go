// Selected controller generation using the provider's real configuration and
// pinned Upjet generator. This does not regenerate the whole provider package.
package main

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"strings"

	ujconfig "github.com/crossplane/upjet/v2/pkg/config"
	"github.com/crossplane/upjet/v2/pkg/pipeline"
	"github.com/hashicorp/terraform-provider-aws/xpprovider"
	"github.com/upbound/provider-aws/v2/config"
)

func must(err error) {
	if err != nil {
		panic(err)
	}
}

func main() {
	source := flag.String("source", "", "Provider repository root")
	output := flag.String("output", "", "New generation output directory")
	verify := flag.Bool("verify-baseline", false, "Require byte-equal checked-in baseline controllers")
	flag.Parse()
	if *source == "" || *output == "" {
		panic("source and output are required")
	}
	must(os.Mkdir(*output, 0755))
	ctx := context.Background()
	fw, sdk, err := xpprovider.GetProvider(ctx)
	must(err)
	pc, err := config.GetProvider(ctx, fw, sdk, true, false)
	must(err)
	pn, err := config.GetProviderNamespaced(ctx, fw, sdk, true, false)
	must(err)
	rows := []map[string]any{}
	for _, cohort := range []struct {
		scope string
		pc    *ujconfig.Provider
	}{{"cluster", pc}, {"namespaced", pn}} {
		for _, name := range []string{"aws_dynamodb_table", "aws_kms_key", "aws_s3_bucket_versioning"} {
			r, ok := cohort.pc.Resources[name]
			if !ok {
				panic("missing configured resource: " + name)
			}
			group := cohort.pc.RootGroup
			if r.ShortGroup != "" {
				group = strings.ToLower(r.ShortGroup) + "." + group
			}
			version := r.Version
			if r.ControllerReconcileVersion != "" {
				version = r.ControllerReconcileVersion
			}
			ctrlPath := filepath.Join("internal", "controller", cohort.scope)
			typesPath := filepath.Join(cohort.pc.ModulePath, "apis", cohort.scope, strings.Split(group, ".")[0], version)
			generator := pipeline.NewControllerGenerator(filepath.Join(*output, ctrlPath), filepath.Join(*source, "hack"), filepath.Join(cohort.pc.ModulePath, ctrlPath), group, pipeline.WithControllerTemplate(cohort.pc.ControllerTemplate))
			_, err := generator.Generate(r, typesPath, filepath.Join(cohort.pc.ModulePath, cohort.pc.FeaturesPackage))
			must(err)
			relative := filepath.Join(ctrlPath, strings.Split(group, ".")[0], strings.ToLower(r.Kind), "zz_controller.go")
			generated, err := os.ReadFile(filepath.Join(*output, relative))
			must(err)
			baseline, err := os.ReadFile(filepath.Join(*source, relative))
			must(err)
			equal := bytes.Equal(generated, baseline)
			row := map[string]any{"resource": name, "scope": cohort.scope, "kind": r.Kind, "version": version, "path": relative, "disable_name_initializer": r.ExternalName.DisableNameInitializer, "baseline_byte_equal": equal}
			hash := sha256.Sum256(generated)
			row["generated_sha256"] = hex.EncodeToString(hash[:])
			rows = append(rows, row)
			fmt.Println(string(mustJSON(row)))
			if *verify && !equal {
				panic("baseline regeneration differs: " + relative)
			}
		}
	}
	must(os.WriteFile(filepath.Join(*output, "generation.json"), append(mustJSON(rows), '\n'), 0644))
}

func mustJSON(value any) []byte {
	data, err := json.MarshalIndent(value, "", "  ")
	must(err)
	return data
}
