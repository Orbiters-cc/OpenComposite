// SPDX-License-Identifier: MIT
// XR_OBELISK_take_picture: an OpenXR extension of our own, between the OpenVR layer and this runtime.
//
// An OpenVR game hands over each eye in a texture of its own. A layer that turns OpenVR into OpenXR has to copy that into a swapchain image,
// and the runtime copies it again into what the Mac reads. With this the runtime takes it at once from the game's texture to its last place:
// within a begun frame, the first copy as before (the texture is the game's again when the call returns), and no second one.
//
// The layer then chains XrPictureTakenOBELISK to that eye's XrCompositionLayerProjectionView; its subImage.swapchain is not looked at. Any
// refusal means: do as if there were no such extension.
#pragma once
#include <openxr/openxr.h>

#define XR_OBELISK_TAKE_PICTURE_EXTENSION_NAME "XR_OBELISK_take_picture"
#define XR_OBELISK_take_picture_SPEC_VERSION 1
#define XR_TYPE_PICTURE_TAKEN_OBELISK ((XrStructureType)0x4f425401)

typedef struct XrPictureTakenOBELISK {
	XrStructureType type;
	const void* next;
	uint32_t viewIndex;   // 0 left, 1 right
	void* texture;        // ID3D11Texture2D* of the session's device, not multisampled
	uint32_t arraySlice;
	int64_t format;       // the DXGI_FORMAT its values are to be read in, as xrCreateSwapchain would be given it
	XrRect2Di imageRect;  // the eye's part, its first row the highest
} XrPictureTakenOBELISK;

typedef XrResult(XRAPI_PTR* PFN_xrTakePictureOBELISK)(XrSession session, const XrPictureTakenOBELISK* picture);
