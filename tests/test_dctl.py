"""DCTL files (0.397.0): our own reader runs colour-only DCTLs (never Python's exec / eval) and the grade uses one in a
node's LUT slot like a .cube; ones that read the pixel's place, loop or call unknown functions are refused with a
reason. Checked on the maths and on a real render."""
import numpy as np
import pytest

from pr7ve import build, dctl, grade, nodes
from pr7ve.project import Project

SAMPLE = r'''
// a test DCTL with most of what the reader understands
DEFINE_UI_PARAMS(gain, Gain, DCTLUI_SLIDER_FLOAT, 2.0, 0.0, 4.0, 0.1)
DEFINE_UI_PARAMS(mode, Mode, DCTLUI_COMBO_BOX, 1, {ADD, MUL}, {Add, Multiply})
DEFINE_UI_PARAMS(flip, Flip, DCTLUI_CHECK_BOX, 0)
#define HALF 0.5f
__CONSTANT__ float lift = 0.1f;
__DEVICE__ float luma(float3 c) { return 0.2126f * c.x + 0.7152f * c.y + 0.0722f * c.z; }
__DEVICE__ float3 transform(int p_Width, int p_Height, int p_X, int p_Y, float p_R, float p_G, float p_B)
{
    float3 c = make_float3(p_R, p_G, p_B);
    float y = luma(c);   /* Rec. 709 */
    if (y > HALF) {
        return make_float3(1.0f, y, 0.0f);
    } else if (mode == MUL && !flip) {
        c.x *= gain;
    }
    c.y = _fminf(c.y + lift, 1.0f);
    float k = y < 0.1f ? 0.0f : 1.0f;
    return make_float3(c.x * k, c.y, _powf(c.z, 2.0f));
}
'''


def expected(rgb):
    r, g, b = rgb
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    if y > 0.5:
        return 1.0, y, 0.0
    r *= 2
    return (r if y >= 0.1 else 0.0), min(g + 0.1, 1.0), b ** 2


def test_the_reader_follows_the_program():
    p = dctl.Program(SAMPLE)
    rgb = np.random.default_rng(3).random((500, 3))
    got = p.run(rgb)
    want = np.array([expected(x) for x in rgb])
    assert np.allclose(got, want, atol=1e-9)


@pytest.mark.parametrize("text, words", [
    ("__DEVICE__ float3 transform(int p_Width, int p_Height, int p_X, int p_Y, float p_R, float p_G, float p_B) "
     "{ return make_float3(p_X, p_G, p_B); }", "place"),
    ("__DEVICE__ float3 transform(int w, int h, int x, int y, float p_R, float p_G, float p_B) { for (;;) {} }",
     "loops"),
    ("__DEVICE__ float3 transform(int w, int h, int x, int y, float p_R, float p_G, float p_B) "
     "{ return make_float3(system(1), p_G, p_B); }", "Unknown function"),
    ("__import__('os').system('x')", ""),
    ("__DEVICE__ float3 other(float r) { return make_float3(r, r, r); }", "no transform"),
])
def test_refused_with_a_reason(text, words):
    with pytest.raises(dctl.DctlError) as e:
        dctl.Program(text).run(np.zeros((2, 3)))
    assert words.lower() in str(e.value).lower()


def test_used_as_a_nodes_lut(tmp_path, eng):
    path = tmp_path / "warm.dctl"
    path.write_text(r'''
__DEVICE__ float3 transform(int p_Width, int p_Height, int p_X, int p_Y, float p_R, float p_G, float p_B)
{
    return make_float3(_fminf(p_R * 1.5f, 1.0f), p_G, p_B * 0.5f);
}''')
    grade.check_lut(str(path))
    p = Project(160, 90)
    clip = p.add_title("solid", p.tracks[0].id, 0, 10)
    clip.props["card"] = "#806050"
    before = build.Timeline(eng, p).producer.picture(3).pixel(80, 45)
    p.set_props([clip.id], **nodes.node_props(clip, 0, lut=str(path)))
    after = build.Timeline(eng, p).producer.picture(3).pixel(80, 45)
    assert before[0] > 40 and before[2] > 40          # something to change
    want = (min(before[0] * 1.5, 255), before[1], before[2] * 0.5)
    assert abs(after[0] - want[0]) <= 4 and abs(after[1] - want[1]) <= 4 and abs(after[2] - want[2]) <= 4
    bad = tmp_path / "bad.dctl"
    bad.write_text("__DEVICE__ float3 transform(int a, int b, int p_X, int d, float r, float g, float b2) "
                   "{ return make_float3(p_X, g, b2); }")
    with pytest.raises(grade.CubeError):
        grade.check_lut(str(bad))
    p.set_props([clip.id], **nodes.node_props(clip, 0, lut=str(bad)))
    t = build.Timeline(eng, p)
    assert any("bad.dctl" in x for x in t.problems)
