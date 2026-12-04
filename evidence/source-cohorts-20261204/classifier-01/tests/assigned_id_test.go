package clients
import "testing"
func TestLabAssignedIdentityExclusions(t *testing.T) {
    for _, name := range []string{"aws_kms_key", "aws_instance", "aws_vpc", "unknown_resource"} {
        if IsDeterministicExternalName(name) { t.Errorf("assigned or unknown identity incorrectly classified: %s", name) }
    }
}
