#import <dispatch/dispatch.h>
#include <stdlib.h>
#import <Foundation/Foundation.h>
#import <Contacts/Contacts.h>
#include <string.h>
int main(int argc, const char **argv) {
 @autoreleasepool {
    CNContactStore *store=[CNContactStore new];
    if(argc==2 && !strcmp(argv[1],"consent")){
        [store requestAccessForEntityType:CNEntityTypeContacts completionHandler:^(BOOL ok,NSError *err){
            dispatch_async(dispatch_get_main_queue(), ^{exit(ok?0:1);});
        }];
        [[NSRunLoop currentRunLoop] run];
        return 1;
    }
    if([CNContactStore authorizationStatusForEntityType:CNEntityTypeContacts]!=CNAuthorizationStatusAuthorized) return 77;
    BOOL verify=argc==2 && !strcmp(argv[1],"verify");
    if(!verify && (argc!=2 || strcmp(argv[1],"apply"))) return 64;
    NSString *script=[[NSBundle mainBundle] pathForResource:@"sync" ofType:@"py"];
    if(!script) return 66;
    NSTask *task=[NSTask new];
    task.executableURL=[NSURL fileURLWithPath:@"INTERPRETER"];
    task.arguments=verify?@[@"-I",script,@"--offline",@"--verify"]:@[@"-I",script,@"--apply"];
    if(![task launchAndReturnError:NULL]) return 70;
    [task waitUntilExit];
    return task.terminationStatus;
 }
}
