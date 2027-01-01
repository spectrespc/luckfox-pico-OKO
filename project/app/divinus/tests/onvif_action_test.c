/*
 * Host test for onvif_extract_soap_action() in onvif.c.
 *
 * Covers plain actions, namespace prefixes on Body and on the action, and
 * requests without an action (which must return NULL, not crash).
 *
 * Build from project/app/divinus/source/src so the .incbin "res/..." paths in
 * onvif.c resolve relative to that working directory; run the binary from
 * anywhere.
 *
 *   gcc -std=gnu99 -Wall -Wextra -Wno-parentheses -I. \
 *       ../../tests/onvif_action_test.c onvif.c hal/tools.c \
 *       -lpthread -o /tmp/onvif_action_test && /tmp/onvif_action_test
 */
#include <stdio.h>
#include <string.h>

#include "onvif.h"
#include "hal/globals.h"
#include "hal/tools.h"

volatile char graceful = 0, keepRunning = 1;
char chip[16] = "TEST";
struct AppConfig app_config;
NetInfo netinfo;

void network_address(char *address) { strcpy(address, "192.0.2.10"); }

static int failures;

static void check(int condition, const char *name)
{
    if (!condition) {
        fprintf(stderr, "FAIL %s\n", name);
        failures++;
    } else {
        printf("ok %s\n", name);
    }
}

static int action_is(const char *request, const char *expect)
{
    char *action = onvif_extract_soap_action(request);
    return action && !strcmp(action, expect);
}

int main(void)
{
    /* No prefix, with and without attributes */
    check(action_is("<Envelope><Body><GetCapabilities xmlns=\"http://www.onvif.org/ver10/device/wsdl\">"
        "<Category>All</Category></GetCapabilities></Body></Envelope>", "GetCapabilities"),
        "plain action with attribute");
    check(action_is("<Envelope><Body><GetProfiles></GetProfiles></Body></Envelope>",
        "GetProfiles"), "plain action");

    /* Namespace prefixes on the body and on the action */
    check(action_is("<s:Envelope xmlns:s=\"http://www.w3.org/2003/05/soap-envelope\">"
        "<s:Body><tds:GetCapabilities xmlns:tds=\"http://www.onvif.org/ver10/device/wsdl\">"
        "<tds:Category>All</tds:Category></tds:GetCapabilities></s:Body></s:Envelope>",
        "GetCapabilities"), "prefixed action");
    check(action_is("<SOAP-ENV:Envelope><SOAP-ENV:Body>\n  <trt:GetProfiles>\n"
        "</trt:GetProfiles></SOAP-ENV:Body></SOAP-ENV:Envelope>", "GetProfiles"),
        "prefixed action with newlines");

    /* The prefix may be declared higher up, so there is no space after the name */
    check(action_is("<s:Envelope><s:Body><tds:GetSystemDateAndTime/></s:Body></s:Envelope>",
        "GetSystemDateAndTime"), "self-closing action");
    check(action_is("<s:Envelope><s:Body><tds:GetDeviceInformation/></s:Body></s:Envelope>",
        "GetDeviceInformation"), "self-closing device info");

    /* No action at all */
    check(onvif_extract_soap_action("") == NULL, "empty");
    check(onvif_extract_soap_action("<Envelope></Envelope>") == NULL, "no body");
    check(onvif_extract_soap_action("<Envelope><Body></Body></Envelope>") == NULL, "empty body");
    check(onvif_extract_soap_action("<s:Envelope><s:Body/></s:Envelope>") == NULL, "self-closing body");
    check(onvif_extract_soap_action("<Envelope><Body>") == NULL, "truncated body");

    if (failures) {
        fprintf(stderr, "%d check(s) failed\n", failures);
        return 1;
    }
    printf("all ONVIF action tests passed\n");
    return 0;
}
