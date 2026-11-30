import cv2
import numpy as np

im1 = cv2.imread('C:/Users/ADMIN/.gemini/antigravity/brain/5fb11049-9aa7-4c92-81dd-d9cd6b3d8db4/.user_uploaded/media_1796055961218_44af4e8b.jpg')
h, w = im1.shape[:2]
warped_mask = cv2.imread('public/media/test_warped_mask.png', cv2.IMREAD_GRAYSCALE)

# 1. Start with warped_mask
# Notice: the person is strictly in the center: x from ~90 to ~670, y from ~180 to 1024
# Pixels outside x in [70, 700] or y < 160 are CERTAIN background
gc_mask = np.zeros((h, w), dtype=np.uint8) # 0 = cv2.GC_BGD

# Probable foreground: where warped_mask > 100
gc_mask[warped_mask > 80] = cv2.GC_PR_FGD

# Certain foreground: inner core of the person (eroded mask)
kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
inner_fg = cv2.erode((warped_mask > 200).astype(np.uint8), kernel, iterations=2)
gc_mask[inner_fg == 1] = cv2.GC_FGD

# Certain background:
# 1) Outer boundaries
gc_mask[:, :60] = cv2.GC_BGD
gc_mask[:, 710:] = cv2.GC_BGD
gc_mask[:170, :] = cv2.GC_BGD

# 2) Pixels that are clearly vibrant green (paddy field)
b = im1[:, :, 0].astype(float)
g = im1[:, :, 1].astype(float)
r = im1[:, :, 2].astype(float)
is_vibrant_green = (g > r + 15) & (g > b + 20) & (g > 60)
# But don't mark inside certain foreground
gc_mask[is_vibrant_green & (inner_fg == 0)] = cv2.GC_BGD

# 3) Pixels above shoulders (y < 420) that are sky / pale overcast
is_sky = (r > 140) & (g > 140) & (b > 140) & (np.abs(r - g) < 25) & (np.abs(r - b) < 25)
gc_mask[is_sky & (inner_fg == 0) & (np.arange(h)[:, None] < 420)] = cv2.GC_BGD

# 4) Pixels above shoulders that are trees (greenish/brownish foliage above shoulders)
is_trees = (g > r + 8) & (g > b + 8) & (np.arange(h)[:, None] < 420)
gc_mask[is_trees & (inner_fg == 0)] = cv2.GC_BGD

print('Running GrabCut...')
bgdModel = np.zeros((1, 65), np.float64)
fgdModel = np.zeros((1, 65), np.float64)

cv2.grabCut(im1, gc_mask, None, bgdModel, fgdModel, 5, cv2.GC_INIT_WITH_MASK)

# Create binary mask where pixels are FGD or PR_FGD
final_mask = np.where((gc_mask == cv2.GC_FGD) | (gc_mask == cv2.GC_PR_FGD), 255, 0).astype('uint8')

# Clean up mask: keep only the largest connected component (the person)
num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(final_mask)
if num_labels > 1:
    largest_label = 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
    final_mask = np.where(labels == largest_label, 255, 0).astype('uint8')

# Fill internal holes (e.g. inside shirt/tie/suit)
contours, _ = cv2.findContours(final_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
filled_mask = np.zeros_like(final_mask)
cv2.drawContours(filled_mask, contours, -1, 255, thickness=cv2.FILLED)

# Edge feathering / anti-aliasing:
# Blur edges slightly (e.g. radius 1.5 - 2px) for natural anti-aliased cutout edges
feathered = cv2.GaussianBlur(filled_mask.astype(float), (5, 5), 1.0)
feathered = np.clip(feathered, 0, 255).astype(np.uint8)

# Color decontamination (despill):
# Along the boundary where background was green, desaturate residual green fringe
# so edges don't have green halo against dark background
alpha_f = feathered.astype(float) / 255.0
im_rgb = im1.copy().astype(float)

# Despill: replace excess green on edge pixels with average of R and B
edge_pixels = (feathered > 0) & (feathered < 254)
excess_green = im_rgb[:, :, 1] - 0.5 * (im_rgb[:, :, 0] + im_rgb[:, :, 2])
despill_mask = edge_pixels & (excess_green > 0)
im_rgb[despill_mask, 1] = 0.5 * (im_rgb[despill_mask, 0] + im_rgb[despill_mask, 2])
im_clean = np.clip(im_rgb, 0, 255).astype(np.uint8)

# Merge into RGBA
b, g, r = cv2.split(im_clean)
rgba = cv2.merge([b, g, r, feathered])

cv2.imwrite('public/media/test_grabcut_cutout.png', rgba)
print('Done! Saved public/media/test_grabcut_cutout.png')
